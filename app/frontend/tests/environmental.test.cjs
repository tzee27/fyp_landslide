const test = require("node:test");
const assert = require("node:assert/strict");

test("calendar summaries require complete eligible days and preserve units", async () => {
  const {createServer} = await import("vite");
  const vite = await createServer({server:{middlewareMode:true,hmr:false,watch:null},appType:"custom"});
  try {
    const {periods} = await vite.ssrLoadModule("/src/services/environmentPeriods.ts");
    const days = Array.from({length:366},(_,i)=>({date:new Date(Date.UTC(2024,0,1+i)).toISOString().slice(0,10),value:2,coverage:1}));
    assert.equal(periods(days,"Yearly","rainfall")[0].value,732);
    assert.equal(periods(days,"Monthly","runoff")[1].value,58);
    assert.equal(periods(days,"Yearly","moisture")[0].value,2);
    const feb = days.filter(r=>r.date.startsWith("2024-02"));
    assert.equal(periods(feb.slice(1),"Monthly","rainfall")[0].value,null);
    assert.equal(periods([...feb.slice(1),feb[1]],"Monthly","rainfall")[0].value,null);
    assert.equal(periods([{...days[0],coverage:.94}],"Daily","runoff")[0].value,null);
    assert.equal(periods([{...days[0],date:"2024-01-01T00",value:0}],"Hourly","rainfall")[0].value,0);
  } finally {await vite.close();}
});

test('measurement labels preserve units and tiny curvature values', async()=>{
 const {createServer}=await import('vite');const vite=await createServer({server:{middlewareMode:true,hmr:false,watch:null},appType:'custom'});
 try{const m=await vite.ssrLoadModule('/src/services/measurementLabels.ts');
 assert.equal(Object.keys(m.measurements).length,27);
 assert.equal(m.measurementLabel('soil_bdod_surface'),'Surface Soil Bulk Density (g/cm³)');
 assert.notEqual(Number(m.measurementValue(-0.00000024)),0);
 assert.equal(m.measurementValue(null),'Unavailable');
 const React=require('react');
 const {renderToStaticMarkup}=require('react-dom/server');
 const {IncidentEnvironment}=await vite.ssrLoadModule('/src/components/IncidentReview.tsx');
 assert.equal(renderToStaticMarkup(React.createElement(IncidentEnvironment,{record:{id:'historical-fixture',kind:'historical'}})),'');
 assert.equal(renderToStaticMarkup(React.createElement(IncidentEnvironment,{record:{id:'pending-fixture',kind:'news-lead',enrichment:{status:'awaiting verified coordinates/date'}}})), '');
 const html=renderToStaticMarkup(React.createElement(IncidentEnvironment,{record:{id:'approved-fixture',kind:'new-inventory',enrichment:{status:'complete',features:{elevation_m:{value:12,source:'Fixture',sourceVersion:'test',window:{}}}}}}));
 assert.equal((html.match(/Incident-point environment/g)||[]).length,1);assert.match(html,/Elevation \(m\)/);assert.doesNotMatch(html,/Pending review|Not connected/);
 }finally{await vite.close();}
});
