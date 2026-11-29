import test from 'node:test';import assert from 'node:assert/strict';
import {incomingReport,possibleOverlap,normalizeDate} from '../src/core.js';
test('area-level ADINet reports get area, not invented coordinates',()=>{let r=incomingReport({source:'ADINET',source_id:'AHA-FL-2026-000917-MYS',url:'https://example.com/917',title:'Malaysia Landslides and Flooding',description:'landslide in Hulu Langat Selangor',report_date:'2026-10-01'});assert.equal(r.locality,'Hulu Langat');assert.equal(r.latitude,null);assert.equal(r.occurrence_date,null);assert.equal(r.ml_eligible,0);});
test('news report date not promoted to occurrence date',()=>{let r=incomingReport({source:'NEWS',url:'https://example.com/a',title:'landslide Kampung Raja',report_date:'2025-01-06'});assert.equal(r.occurrence_date,null);});
test('cross-source same locality and near report dates is only possible overlap',()=>{let a={source:'A',source_id:'a',report_date:'2026-09-21',locality:'Hulu Langat'},b={source:'B',source_id:'b',report_date:'2026-10-01',locality:'Hulu Langat'};assert.equal(possibleOverlap(a,b),'REVIEW_NEARBY_REPORTS');});
test('unrelated hazards excluded',()=>assert.equal(incomingReport({source:'AM BEE',url:'https://example.com/fire',title:'Wildfire in Pahang'}),null));
test('invalid dates do not get accepted',()=>assert.equal(normalizeDate('not-a-date'),null));
