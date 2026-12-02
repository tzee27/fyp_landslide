"""Isolated fixtures only: never approve or enrich the real inventory."""
import json
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from unittest.mock import Mock
import incident_updates as incidents
import collect_landslides as collector


class IncidentEnrichmentTests(unittest.TestCase):
    def review(self,**changes):
        return incidents.Review(**{'occurrence_date':'2026-11-19','longitude':101.6,'latitude':4.6,
            'location_evidence':'https://example.org/fixture','review_notes':'ISOLATED TEST FIXTURE',
            'distinct_occurrence_reviewed':True,'coordinate_precision':'confirmed_point','uncertainty_m':20,**changes})

    def test_pre_event_windows_and_order(self):
        reference=incidents.pre_event_reference('2026-11-19')
        self.assertEqual(reference,date(2026,11,18))
        rain=incidents.feature_provenance('rain_7d_mm',reference)
        self.assertEqual(rain['window'],{'start':'2026-11-11T00:00:00Z','endExclusive':'2026-11-18T00:00:00Z'})
        metadata,_=incidents.feature_contract()
        self.assertEqual(len(metadata['features']),26)
        self.assertEqual(metadata['features'][-1],'runoff_30d_mm')
        self.assertNotIn('landcover_pre_event_class',metadata['features'])
        self.assertIn('2025',incidents.feature_provenance('ndvi_pre_event',reference)['sourceVersion'])

    def test_queue_retry_cache_and_coordinate_change(self):
        with TemporaryDirectory() as tmp,patch.object(incidents,'DATABASE',Path(tmp)/'test.sqlite3'):
            with closing(incidents.connect()) as db,db:
                incidents.queue_enrichment('fixture',self.review(),db)
            self.assertEqual(incidents.enrichment_status('fixture')['status'],'queued')
            self.assertTrue(incidents.enrichment_step(None))
            self.assertEqual(incidents.enrichment_status('fixture')['status'],'source unavailable')
            self.assertFalse(incidents.enrichment_step(None))
            with closing(incidents.connect()) as db,db:
                db.execute("UPDATE enrichment SET status='queued'")
            def extracted(payload,project):
                return {**payload,'missingFeatures':[],'features':{'fixture':{'value':1}},'completeness':1,'compatibility':'compatible 26-feature inputs'}
            with patch.object(incidents,'extract_incident_environment',side_effect=extracted) as adapter:
                self.assertTrue(incidents.enrichment_step('fixture-project'))
                self.assertFalse(incidents.enrichment_step('fixture-project'))
                self.assertEqual(adapter.call_count,1)
            with closing(incidents.connect()) as db,db:
                incidents.queue_enrichment('fixture',self.review(),db)
            self.assertEqual(incidents.enrichment_status('fixture')['status'],'complete')
            with closing(incidents.connect()) as db,db:
                incidents.queue_enrichment('fixture',self.review(longitude=101.61),db)
            self.assertEqual(incidents.enrichment_status('fixture')['status'],'queued')

    def test_approximate_coordinates_never_queue(self):
        with TemporaryDirectory() as tmp,patch.object(incidents,'DATABASE',Path(tmp)/'test.sqlite3'):
            with closing(incidents.connect()) as db,db:
                incidents.queue_enrichment('fixture',self.review(coordinate_precision='approximate_locality'),db)
            self.assertFalse(incidents.enrichment_step('fixture-project'))

    def test_actual_adapter_orchestration_complete_ood_and_missing(self):
        import pandas as pd
        from temporal_national import DATED
        metadata,support=incidents.feature_contract();names=metadata['features']
        midpoint={n:(support['minimum'][n]+support['maximum'][n])/2 for n in names}
        def network(rows,root,feature,**kwargs):rows[feature]=midpoint[feature]
        def terrain(rows):
            for n in ['profile_curvature_m_inv','plan_curvature_m_inv','topographic_wetness_index','merit_upstream_area_km2']:rows[n]=midpoint[n]
        def static(rows,*args):
            for n in names:
                if n not in DATED:rows[n]=midpoint[n]
        for mode in ('complete','ood','missing'):
            values={n:midpoint[n] for n in DATED}
            if mode=='ood':values['rain_1d_mm']=support['maximum']['rain_1d_mm']+1
            if mode=='missing':values['rain_1d_mm']=None
            request={'longitude':101.6,'latitude':4.6,'date':'2026-11-19'}
            digest=Mock();digest.hexdigest.return_value='a17c9ace7bb2c0a5af50ec30ad7a8d4b5bcb9a3642164479c1684f19544f13a8'
            with patch('pilot_environment.sample_network',side_effect=network),patch('sample_static_pilot.sample_derivatives',side_effect=terrain),patch('pilot_environment.sample_earth_engine',side_effect=static),patch('temporal_national.source_stack',return_value=(None,None,None,{},{})),patch('temporal_national.extract_dated',return_value=pd.DataFrame([{'cell_id':'incident-point',**values}])),patch('hashlib.file_digest',return_value=digest):
                result=incidents.extract_incident_environment({'request':request,'features':{}},'fixture-project')
            self.assertEqual(list(result['features']),names)
            self.assertEqual(result['compatibility'],{'complete':'compatible 26-feature inputs','ood':'severe OOD','missing':'incomplete inputs'}[mode])
            self.assertNotIn('score',result)

    def test_availability_provenance(self):
        occurrence=date(2026,11,19)
        self.assertEqual(incidents.assessment_timing('2026-11-18T01:00:00Z',None,occurrence),'availability unknown')
        self.assertEqual(incidents.assessment_timing('2026-11-18T01:00:00Z','2026-11-18T02:00:00Z',occurrence),'prospective monitoring')
        self.assertEqual(incidents.assessment_timing('2026-11-20T01:00:00Z',None,occurrence),'retrospective reconstruction')

    def test_collection_resume_and_filter_before_batch(self):
        with TemporaryDirectory() as tmp:
            directory=Path(tmp)
            known={f'https://www.jkr.gov.my/old{i}':{'status':'skipped'} for i in range(45)}
            (directory/'collection.json').write_text(json.dumps({'articles':{},'events':[], 'processed_urls':known}))
            links=list(known)+['https://www.jkr.gov.my/new']
            with patch.object(collector,'search_bernama',return_value=links),patch.object(collector,'discover',return_value=[]),patch.object(collector,'gdelt',return_value=[]),patch.object(collector,'fetch',return_value='<title>Not a landslide</title>') as fetch:
                collector.collect(date(2026,1,1),date(2026,12,1),directory,batch_size=1)
                self.assertEqual(fetch.call_count,1)
                collector.collect(date(2026,1,1),date(2026,12,1),directory,batch_size=1)
                self.assertEqual(fetch.call_count,1)

    def test_foreign_and_explicit_occurrence(self):
        url='https://www.bernama.com/en/news.php?id=fixture'
        html='<meta property="article:published_time" content="2026-11-22"><h1>Landslide in Jalan Uji, Kelantan</h1><p>A landslide occurred on 19 November 2026 in Jalan Uji, Kelantan.</p>'
        result=collector.extract(url,collector.Page(html))
        self.assertEqual(result['occurrence_date'],'2026-11-19')
        self.assertIsNone(collector.extract(url,collector.Page(html.replace('Jalan Uji, Kelantan','Nepal'))))
        self.assertEqual(collector.exclusion_reason('Party wins landslide election victory in Melaka'),'figurative/non-geological landslide')

    def test_saved_assessment_point_fixture(self):
        with patch.dict('os.environ',{'LANDSLIDE_RESEARCH_PREVIEW':'1'}):
            matched=incidents.match_assessment({'coordinates':[101.6,4.6],'occurredAt':'2026-11-25'})
        self.assertEqual(matched['assessmentDate'],'2026-11-24')
        self.assertEqual(matched['ageDays'],1)
        self.assertEqual(matched['modelArtifactHash'],'d4b2561b1357ab2d4a085736e8b25daf06ac9dbf4d0dc22e43a94746557aa3da')
        self.assertEqual(matched['monitoring'],'retrospective reconstruction')
        if matched['status']!='supported':self.assertIsNone(matched['margin'])

    def test_private_review_snapshot_preserves_approval(self):
        with TemporaryDirectory() as tmp,patch.object(incidents,'DATABASE',Path(tmp)/'test.sqlite3'),patch.object(incidents,'COLLECTION',Path(tmp)/'collection.json'):
            payload={'collection':{'events':[]},'reviews':[{'id':'fixture','payload':self.review().model_dump_json(),'lead_snapshot':'{}','approved_at':'2026-12-01T00:00:00Z'}]}
            incidents.merge_private_incidents(payload)
            incidents.merge_private_incidents(payload)
            payload['reviews'][0]['payload']=self.review(longitude=101.7).model_dump_json()
            with self.assertRaisesRegex(ValueError,'Conflicting reviewed'):incidents.merge_private_incidents(payload)
            with closing(incidents.connect()) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM reviews').fetchone()[0],1)

    def test_reference_summary_counts(self):
        from environmental_ranges import reference_summary
        result=reference_summary('elevation','Whole Malaysia')
        self.assertEqual(result['n']+result['missing'],result['total'])
        self.assertEqual(sum(r['count'] for r in result['chart']),result['n'])
        self.assertLessEqual(result['statistics']['min'],result['statistics']['median'])

class ModelImpactTests(unittest.TestCase):
    def fixture(self):
        import model_evaluation as impact
        metadata,support=incidents.feature_contract()
        record={'id':'isolated-impact','title':'Fixture','kind':'new-inventory','evidenceStatus':'approved',
                'distinctOccurrenceReviewed':True,'coordinatePrecision':'confirmed_point','uncertaintyMetres':20,
                'datePrecision':'day','occurredAt':'2026-11-19','coordinates':[101.6,4.6],'state':'Perak'}
        record['enrichment']={'status':'complete','featureOrder':metadata['features'],'observationEndExclusive':'2026-11-18T00:00:00Z',
            'request':{'model':metadata['artifact_sha256'],'features':metadata['features'],'date':record['occurredAt'],'longitude':101.6,'latitude':4.6},
            'features':{n:{'value':(support['minimum'][n]+support['maximum'][n])/2} for n in metadata['features']}}
        return record,metadata,support

    def test_impact_eligibility_rejects_unsafe_inputs(self):
        import model_evaluation as impact
        from copy import deepcopy
        record,metadata,support=self.fixture()
        with patch.object(incidents,'historical_matches',return_value=[]),patch.object(incidents,'coordinate_geography',return_value={'nationalBoundary':True,'stateAgreement':'match','states':['Perak']}):
            self.assertEqual(impact.impact_eligibility(record,metadata,support),[])
            for field,value in [('kind','news-lead'),('datePrecision','month'),('uncertaintyMetres',101),('distinctOccurrenceReviewed',False)]:
                altered=deepcopy(record);altered[field]=value
                self.assertTrue(impact.impact_eligibility(altered,metadata,support))
            record['enrichment']['features'][metadata['features'][0]]['value']=float('nan')
            self.assertTrue(impact.impact_eligibility(record,metadata,support))

    def test_paired_folds_actual_fitting_and_embargo(self):
        import model_evaluation as impact
        import export_susceptibility as base
        import pandas as pd
        import numpy as np
        rng=np.random.default_rng(4);rows=[]
        for group in range(60):
            for j,label in enumerate([1,0,0]):
                rows.append({'sample_id':f'fixture-{group}-{j}','matched_event_id':f'g-{group}','spatial_block_id':str(group),
                    'longitude':100+(group%10)*.2+j*.001,'latitude':1+(group//10)*.3,
                    'target':label,**dict(zip(base.FEATURES['temporal'],rng.normal(label*.3,1,26)))})
        original=pd.DataFrame(rows)
        extra=original.iloc[:3].copy();extra['sample_id']=['extra1','extra2','extra3'];extra['matched_event_id']='extra';extra['spatial_block_id']='new';extra['latitude']=7
        result=impact.paired_impact(original,extra)
        self.assertEqual(result['evaluationRows'],180)
        self.assertEqual(result['addedBackgrounds'],2)
        self.assertEqual(len(result['folds']),3)
        for fold in result['folds']:
            self.assertGreaterEqual(fold['minimumAddedDistanceKm'],5)
            self.assertEqual(fold['evaluationLandslides']*2,fold['evaluationBackgrounds'])
            self.assertEqual(fold['addedLandslides'],1)
        for name,change in result['change'].items():self.assertAlmostEqual(change,result['expanded'][name]-result['original'][name])
        with self.assertRaises(ValueError):impact.paired_impact(original,extra.iloc[:2])
        # A group touching validation must be excluded as a whole in that fold.
        extra['latitude']=original.iloc[0].latitude;extra['longitude']=original.iloc[0].longitude
        result=impact.paired_impact(original,extra)
        self.assertTrue(any(f['addedLandslides']==0 for f in result['folds']))

    def test_completed_impact_request_is_cached(self):
        import model_evaluation as impact
        import validate_modis_replacement as candidate
        import export_susceptibility as base
        import pandas as pd
        record,_,_=self.fixture()
        with TemporaryDirectory() as tmp,patch.object(incidents,'DATABASE',Path(tmp)/'fixture.sqlite3'),patch.object(incidents,'read_updates',return_value=([],[record],None)),patch.object(impact,'impact_eligibility',return_value=[]),patch.object(candidate,'verify'),patch.object(base,'development_rows',return_value=pd.DataFrame()),patch.object(impact,'prepare_impact_groups',return_value=pd.DataFrame()),patch.object(impact,'paired_impact',return_value={'status':'complete','original':{},'expanded':{},'change':{}}) as fit:
            first=impact.request_impact([record['id']]);second=impact.request_impact([record['id']])
            self.assertEqual(first['requestId'],second['requestId']);self.assertTrue(second['cached']);self.assertEqual(fit.call_count,1)
            with self.assertRaises(ValueError):impact.request_impact(['unapproved'])

    def test_original_sampling_definitions_without_notebook_execution(self):
        import model_evaluation as impact
        scope=impact.original_sampling_functions()
        self.assertEqual(scope['historical_glc'](101,4,2026),(None,'YEAR_OUTSIDE_GLC_2000_2022'))
        lon,lat=scope['destination'](101,4,10,0)
        self.assertAlmostEqual(lon,101);self.assertGreater(lat,4)
