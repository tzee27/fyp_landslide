"""Isolated inference integrity tests; never write to research assessment history."""
import json
import shutil
import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import temporal_national as temporal
from validate_modis_replacement import verify


class TemporalTests(unittest.TestCase):
    def test_tile_provenance_cache_invalidates_changed_files(self):
        import hashlib
        import os
        from national_api import verified_research_tile
        with TemporaryDirectory() as tmp:
            grid, tile = Path(tmp)/'grid.json', Path(tmp)/'tile.json'
            grid.write_bytes(b'grid')
            metadata = {'assessmentDate': '2026-11-24', 'modelSha256': 'frozen',
                        'gridSha256': hashlib.sha256(grid.read_bytes()).hexdigest()}
            tile.write_text(json.dumps({'assessment': metadata}))
            def check():
                ts, gs = tile.stat(), grid.stat()
                return verified_research_tile(str(tile), ts.st_mtime_ns, ts.st_size,
                    str(grid), gs.st_mtime_ns, gs.st_size, '2026-11-24', 'frozen')
            verified_research_tile.cache_clear()
            self.assertTrue(check())
            self.assertTrue(check())
            self.assertEqual(verified_research_tile.cache_info().hits, 1)
            previous = grid.stat().st_mtime_ns
            grid.write_bytes(b'evil')
            os.utime(grid, ns=(previous + 1000000, previous + 1000000))
            with self.assertRaises(ValueError):
                check()
            grid.write_bytes(b'grid')
            metadata['modelSha256'] = 'wrong!'
            previous = tile.stat().st_mtime_ns
            tile.write_text(json.dumps({'assessment': metadata}))
            os.utime(tile, ns=(previous + 1000000, previous + 1000000))
            with self.assertRaises(ValueError):
                check()
            verified_research_tile.cache_clear()

    def test_restore_skips_retired_cover_in_older_publications(self):
        import gzip
        import hashlib
        import cloud_publication as cloud
        observations = b'{"rows":[],"regions":[]}'
        encoded = gzip.compress(observations)
        digest = hashlib.sha256(encoded).hexdigest()
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / 'observations.json'
            with patch.object(cloud.env, 'OUTPUT', target), patch.object(cloud, 'request') as request:
                request.return_value.content = encoded
                cloud.restore({'manifest': {'dynamic-world/2026.json': 'retired', 'observations.json': digest}})
                request.assert_called_once_with('GET', '/api/blob/'+digest)
                self.assertEqual(target.read_bytes(), observations)

    def test_same_year_reuses_annual_values(self):
        import pandas as pd
        from datetime import date
        from validate_modis_replacement import CANDIDATE
        source=temporal.TEMPORAL_ROOT/'2026-11-22-10000'
        coverage=json.loads((source/'coverage.json').read_text())
        table=pd.read_csv(source/'temporal_features.csv')
        def extraction(cells,*args,annual=None,**kwargs):
            self.assertIsNotNone(annual)
            pd.testing.assert_frame_equal(annual,table.set_index('cell_id')[temporal.DATED[:3]])
            return table[['cell_id',*temporal.DATED]]
        with TemporaryDirectory() as tmp, patch.object(temporal,'extract_dated',side_effect=extraction):
            output=temporal.build(date(2026,11,23),'fixture',candidate_artifact=CANDIDATE,
                output_directory=Path(tmp),annual_directory=source,
                checked_sources=(None,None,None,coverage['sourceCounts'],dict(coverage['sourceProvenance'])))
            self.assertEqual(output['sourceProvenance']['annualReusedFrom'],'2026-11-22')

    def test_new_assessment_stages_and_failure_preserves_previous(self):
        source = temporal.TEMPORAL_ROOT/'2026-11-22-10000'
        previous=json.loads((source/'coverage.json').read_text())
        stamp=int(datetime(2026,11,23,tzinfo=UTC).timestamp()*1000)
        ee=SimpleNamespace(Initialize=lambda **kwargs:None,
            ImageCollection=lambda asset:SimpleNamespace(aggregate_max=lambda _:SimpleNamespace(getInfo=lambda:stamp)))
        def fixture_build(reference, project, **kwargs):
            stage=kwargs['output_directory']; shutil.copytree(source,stage)
            coverage=json.loads((stage/'coverage.json').read_text()); coverage['assessmentDate']=reference.isoformat()
            temporal.atomic_json(stage/'coverage.json',coverage)
            for tile in coverage['tiles']:
                path=stage/tile['id']/'temporal_assessment.geojson'
                data=json.loads(path.read_text()); data['assessment']['assessmentDate']=reference.isoformat()
                temporal.atomic_json(path,data)
            return coverage
        from validate_modis_replacement import CANDIDATE
        for corrupt in (False,True):
            with TemporaryDirectory() as tmp, patch.object(temporal,'TEMPORAL_ROOT',Path(tmp)), patch.dict('sys.modules',{'ee':ee}), patch('national_api.locate',return_value=(source,previous)), patch.object(temporal,'source_stack',return_value=('fixture',)), patch.object(temporal,'build',side_effect=fixture_build):
                if corrupt:
                    with patch.object(temporal,'validate_assessment',side_effect=ValueError('fixture corruption')):
                        with self.assertRaises(ValueError): temporal.refresh_latest('fixture',CANDIDATE)
                    self.assertEqual(list(Path(tmp).glob('????-??-??-10000')),[])
                    self.assertEqual(json.loads((Path(tmp)/'refresh.json').read_text())['state'],'failed')
                else:
                    result=temporal.refresh_latest('fixture',CANDIDATE)
                    self.assertTrue((Path(tmp)/(result['assessmentDate']+'-10000')).is_dir())
                    self.assertIn('completedAt',result)
                self.assertEqual(json.loads((source/'coverage.json').read_text()),previous)

    def test_timestamp_sequences(self):
        cutoff = 40 * 86400000
        for step in (1800000, 86400000):
            slots = list(range(cutoff-30*86400000, cutoff, step))
            temporal.validate_timestamps(slots, cutoff, step, 'fixture')
            for invalid in (slots[:-1], slots+[slots[0]], [slots[0]+1, *slots[1:]]):
                with self.assertRaises(temporal.SourceIncomplete):
                    temporal.validate_timestamps(invalid, cutoff, step, 'fixture')

    def test_lock(self):
        with TemporaryDirectory() as tmp, patch.object(temporal, 'TEMPORAL_ROOT', Path(tmp)):
            with temporal.refresh_lock():
                with self.assertRaises(OSError):
                    with temporal.refresh_lock():
                        self.fail('Concurrent writer acquired the lock')
            with temporal.refresh_lock():
                pass

    def test_export_integrity_and_masking(self):
        model_hash = verify()['artifact_sha256']
        source = temporal.TEMPORAL_ROOT/'2026-11-22-10000'
        with TemporaryDirectory() as tmp:
            stage = Path(tmp)/'assessment'
            shutil.copytree(source, stage)
            coverage = temporal.validate_assessment(stage, model_hash)
            tile = stage/coverage['tiles'][0]['id']/'temporal_assessment.geojson'
            original = tile.read_bytes()
            data = json.loads(original)
            data['features'][0]['geometry']['coordinates'] = []
            tile.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                temporal.validate_assessment(stage, model_hash)
            tile.write_bytes(original)
            data = json.loads(original)
            unsupported = next(f for f in data['features'] if f['properties']['supportStatus'] != 'supported')
            unsupported['properties']['score'] = 1.0
            tile.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                temporal.validate_assessment(stage, model_hash)
            tile.unlink()
            with self.assertRaises(FileNotFoundError):
                temporal.validate_assessment(stage, model_hash)
            self.assertEqual((source/coverage['tiles'][0]['id']/'temporal_assessment.geojson').read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
