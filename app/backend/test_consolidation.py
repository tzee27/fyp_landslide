"""Isolated guards and raster publication tests; no held-out predictors or live sources."""
import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image
import export_daily_map as maps
import validate_modis_replacement as candidate


class ConsolidationTests(unittest.TestCase):
    def test_catalog_uses_interval_end_runoff_diagnostics(self):
        import environmental_ranges as ranges
        hourly=maps.SOURCES['runoff_hourly'][0]
        rain=maps.SOURCES['rainfall'][0]
        with TemporaryDirectory() as folder, patch.object(ranges.env,'OUTPUT',Path(folder)/'observations.json'), patch.object(ranges,'source_bounds',return_value=('2000-01-01','2026-11-28','source-stamp')), patch.object(ranges.env,'observations',return_value={'sources':{'rainfall':{},'runoff_hourly':{},'moisture_hourly':{}},'rows':[],'regions':['Whole Malaysia'],'refreshedAt':'cached-stamp'}):
            Path(folder,'source-availability.json').write_text(json.dumps({'products':{hourly:{'recentDays':{'day':{'slots':23}},'intervalEndDays':{'day':{'slots':24}}},rain:{'recentDays':{}}}}))
            sources=ranges.catalog()['sources']
            self.assertEqual(sources['runoff_hourly']['recentDays']['day']['slots'],24)
            self.assertEqual(sources['moisture_hourly']['recentDays']['day']['slots'],23)

    def test_invalid_cloud_pair_never_replaces_previous_files(self):
        import gzip,hashlib,io
        from types import SimpleNamespace
        import cloud_publication as cloud
        with TemporaryDirectory() as folder, patch.object(cloud,'FRONT',Path(folder)):
            png=io.BytesIO();Image.fromarray(np.full((4,4,4),255,dtype=np.uint8)).save(png,format='PNG')
            contents={'maps/environmental-map-dates.json':json.dumps({'rainfall':{'2026-11-28':{}}}).encode(),
                      'maps/rainfall-2026-11-28-west.png':png.getvalue(),
                      'maps/rainfall-2026-11-28-east.png':b'invalid image'}
            blobs={};manifest={}
            for key,content in contents.items():
                encoded=gzip.compress(content);digest=hashlib.sha256(encoded).hexdigest();blobs[digest]=encoded;manifest[key]=digest
            target=Path(folder)/'rainfall-2026-11-28-west.png';target.write_bytes(b'previous')
            with patch.object(cloud,'request',side_effect=lambda method,path:SimpleNamespace(content=blobs[path.rsplit('/',1)[-1]])):
                with self.assertRaises(OSError):cloud.restore({'manifest':manifest})
            self.assertEqual(target.read_bytes(),b'previous')

    def test_live_registry_versions_and_all_model_comparators(self):
        from fastapi.testclient import TestClient
        import main
        client=TestClient(main.app)
        dashboard=client.get('/api/dashboard').json()
        self.assertEqual(len(dashboard['modelComparison']),10)
        self.assertIn('Pending',dashboard['academicEvaluation']['status'])
        registry=client.get('/api/environmental-maps/environmental-map-dates.json').json()
        for factor in ('rainfall','moisture','runoff'):
            day=max(registry[factor]);version=registry[factor][day]['version']
            for part in ('west','east'):
                route=f'/api/environmental-maps/{factor}-{day}-{part}.png'
                self.assertEqual(client.get(route,params={'v':version}).status_code,200)
                self.assertEqual(client.get(route,params={'v':'stale-version'}).status_code,409)

    def test_academic_guard_precedes_any_reserved_predictor_read(self):
        with TemporaryDirectory() as folder, patch.object(candidate,'ACADEMIC_APPROVAL',Path(folder)/'absent.json'), patch.object(candidate.base,'development_rows') as loader:
            with self.assertRaises(PermissionError):candidate.prepare_heldout_network()
            loader.assert_not_called()

    def test_synthetic_metrics_and_undefined_classes(self):
        result=candidate.academic_metrics([0,0,1,1],[-2,-1,1,2])
        self.assertEqual(result['confusion_matrix'],[[2,0],[0,2]])
        self.assertEqual(result['roc_auc'],1)
        self.assertEqual(result['specificity'],1)
        self.assertIsNone(candidate.academic_metrics([],[])['roc_auc'])
        self.assertIsNone(candidate.academic_metrics([1],[1])['specificity'])

    def test_second_file_install_failure_rolls_back_pair_and_registry(self):
        with TemporaryDirectory() as folder:
            destination=Path(folder)/'out';stage=Path(folder)/'stage';destination.mkdir();stage.mkdir()
            names=['rainfall-2026-11-28-west.png','rainfall-2026-11-28-east.png','environmental-map-dates.json']
            for name in names:(destination/name).write_bytes(b'old');(stage/name).write_bytes(b'new')
            original=maps.os.replace
            def install(source,target):
                if str(source).endswith('east.png'):raise OSError('fixture failed second install')
                original(source,target)
            with patch.object(maps.os,'replace',side_effect=install):
                with self.assertRaises(OSError):maps.commit_pair(stage,destination,'rainfall','2026-11-28',{})
            for name in names:self.assertEqual((destination/name).read_bytes(),b'old')

    def test_no_change_revisions_and_failed_generation(self):
        with TemporaryDirectory() as folder, patch.object(maps,'OUT',Path(folder)), patch.object(maps,'initialize_earth_engine'), patch.object(maps,'observations',return_value={'rows':[{'factor':'rainfall','date':'2026-11-28','region':'Whole Malaysia','coverage':1}]}), patch.object(maps,'period_image',return_value=(None,None,48,['early'])) as product:
            def render(value,projection,factor,key,stage):
                for part in ('west','east'):
                    Image.fromarray(np.full((4,4,4),255,dtype=np.uint8)).save(stage/f'{factor}-{key}-{part}.png')
            with patch.object(maps,'render_pair',side_effect=render) as rendering:
                self.assertEqual(maps.export_daily_map('fixture','rainfall',date(2026,11,28))['state'],'updated')
                self.assertEqual(maps.export_daily_map('fixture','rainfall',date(2026,11,28))['state'],'no-change')
                self.assertEqual(rendering.call_count,1)
                product.return_value=(None,None,48,['final'])
                self.assertEqual(maps.export_daily_map('fixture','rainfall',date(2026,11,28))['state'],'updated')
                self.assertEqual(rendering.call_count,2)
            before={p.name:p.read_bytes() for p in Path(folder).glob('*.png')}
            product.return_value=(None,None,48,['revised'])
            with patch.object(maps,'render_pair',side_effect=ValueError('fixture invalid east raster')) as failed:
                result=maps.refresh_display_factor('fixture','rainfall','2026-11-28')
                self.assertEqual(result['state'],'stale');self.assertEqual(failed.call_count,1)
            self.assertEqual(before,{p.name:p.read_bytes() for p in Path(folder).glob('*.png')})
            registry=json.loads((Path(folder)/'environmental-map-dates.json').read_text())
            self.assertEqual(registry['rainfall']['2026-11-28']['refresh']['state'],'stale')


if __name__=='__main__':unittest.main()
