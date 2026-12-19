const test=require('node:test');
const assert=require('node:assert/strict');
const pagination=require('../earth-watch-quality-pagination.js');

test('quality query requests the selected page with stable source and measurement filters',()=>{
 const params=pagination.buildQuery({offset:200,pageSize:100,period:'all'});
 assert.equal(params.get('source_id'),'afad-earthquake');
 assert.equal(params.get('measurement_type'),'earthquake');
 assert.equal(params.get('limit'),'100');
 assert.equal(params.get('offset'),'200');
 assert.equal(params.get('max_age_seconds'),'86400');
 assert.equal(params.get('future_tolerance_seconds'),'300');
 assert.equal(params.has('observed_from'),false);
});

test('quality query converts the selected period to an exact observed_from boundary',()=>{
 const now=Date.parse('2026-12-18T12:00:00.000Z');
 const params=pagination.buildQuery({offset:0,pageSize:50,period:'24',now});
 assert.equal(params.get('limit'),'50');
 assert.equal(params.get('observed_from'),'2026-12-17T12:00:00.000Z');
});

test('quality query rejects invalid page sizes and periods',()=>{
 assert.throws(()=>pagination.buildQuery({pageSize:0}),/pageSize/);
 assert.throws(()=>pagination.buildQuery({period:'-1'}),/period/);
 assert.throws(()=>pagination.buildQuery({period:'unknown'}),/period/);
});

test('quality page normalizes observations, assessments and next-page metadata',()=>{
 const page=pagination.normalizePage({
  offset:100,total:235,has_more:true,next_offset:200,
  reports:[
   {observation:{source_record_id:'r-101',observed_at:'2026-12-18T10:00:00Z'},assessment:'partial',findings:[{code:'missing_coordinates'}]},
   {observation:{source_record_id:'r-102'},assessment:'complete',findings:[]},
   {assessment:'invalid',findings:[]}
  ]
 },100,100);
 assert.equal(page.offset,100);
 assert.equal(page.total,235);
 assert.equal(page.pageNumber,2);
 assert.equal(page.hasMore,true);
 assert.equal(page.nextOffset,200);
 assert.equal(page.items.length,2);
 assert.deepEqual(page.qualityEntries,[
  ['r-101',{assessment:'partial',findings:['missing_coordinates']}],
  ['r-102',{assessment:'complete',findings:[]}]
 ]);
});

test('quality page prevents a non-advancing next offset from creating an endless loop',()=>{
 const page=pagination.normalizePage({offset:100,has_more:true,next_offset:100,reports:[]},100,100);
 assert.equal(page.hasMore,true);
 assert.equal(page.nextOffset,null);
});

test('large archive metadata remains bounded to the requested page',()=>{
 const reports=Array.from({length:100},(_,index)=>({
  observation:{source_record_id:'record-'+(50001+index),value:{magnitude:2}},
  assessment:index%2?'partial':'complete',
  findings:[]
 }));
 const page=pagination.normalizePage({offset:50000,total:100000,has_more:true,next_offset:50100,reports},50000,100);
 assert.equal(page.total,100000);
 assert.equal(page.pageNumber,501);
 assert.equal(page.items.length,100);
 assert.equal(page.qualityEntries.length,100);
 assert.equal(page.nextOffset,50100);
 assert.equal(page.items.some(item=>item.source_record_id==='record-1'),false);
});

test('quality CSV export scope can contain only the currently loaded page',()=>{
 const {filterQualityItems,buildQualityCsv}=require('../earth-watch-export.js');
 const currentPage=[
  {source_record_id:'page-2-a',value:{province:'Sivas'}},
  {source_record_id:'page-2-b',value:{province:'Ankara'}}
 ];
 const quality=new Map([
  ['page-2-a',{assessment:'complete',findings:[]}],
  ['page-2-b',{assessment:'partial',findings:['missing_coordinates']}],
  ['page-1-only',{assessment:'invalid',findings:[]}]
 ]);
 const selected=filterQualityItems(currentPage,quality,'all');
 const csv=buildQualityCsv(selected,quality);
 assert.match(csv,/page-2-a/);
 assert.match(csv,/page-2-b/);
 assert.doesNotMatch(csv,/page-1-only/);
 assert.equal(filterQualityItems(currentPage,quality,'partial').length,1);
});
