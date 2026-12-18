const test=require('node:test');
const assert=require('node:assert/strict');
const {buildCsv}=require('../earth-watch-export.js');
test('UTF-8 BOM, Turkish text, delimiters and quotes',()=>{const csv=buildCsv([{observed_at:'2026-12-18T00:00:00Z',value:{magnitude:4.2,province:'Sivas',location:'Merkez; Çarşı "A"'},geometry:{coordinates:[37,39.7]}}]);assert.ok(csv.startsWith('\uFEFF'));assert.match(csv,/"Sivas"/);assert.match(csv,/"Merkez; Çarşı ""A"""/);assert.match(csv,/"39.7";"37"/);});
test('spreadsheet formula injection is neutralized in text fields',()=>{const csv=buildCsv([{value:{province:'=HYPERLINK("https://bad.example")',location:'  @SUM(1,1)'},source_record_id:'+cmd'}]);assert.match(csv,/"'=HYPERLINK/);assert.match(csv,/"'  @SUM/);assert.match(csv,/"'\+cmd"/);});
test('numeric negative coordinates and missing values are preserved',()=>{const csv=buildCsv([{value:{magnitude:2.1},geometry:{coordinates:[-35.2,0]}}]);assert.match(csv,/"0";"-35.2"/);assert.match(csv,/"2.1"/);assert.match(csv,/"unverified"/);});
test('empty result exports header only',()=>{const csv=buildCsv([]);assert.equal(csv.split('\r\n').length,1);assert.match(csv,/Tarih \(UTC\)/);});

test('record integrity summary counts valid fields without claiming source verification',()=>{
 const result=require('../earth-watch-export.js').assessRecords([
  {observed_at:'2026-12-18T00:00:00Z',source_record_id:'afad-1',quality:'unverified',geometry:{type:'Point',coordinates:[37,39]}},
  {observed_at:'not-a-date',geometry:{type:'Point',coordinates:[200,95]}},
  {observed_at:'2026-12-18T00:00:00Z',observation_id:'anka-3'}
 ]);
 assert.deepEqual(result,{total:3,validCoordinates:1,missingOrInvalidCoordinates:2,validTimestamps:2,missingOrInvalidTimestamps:1,identifiedRecords:2,missingRecordIds:1,unverified:3});
});

test('quality CSV uses real UTF-8 BOM and CRLF records',()=>{
 const {buildQualityCsv}=require('../earth-watch-export.js');
 const csv=buildQualityCsv([{observed_at:'2026-12-18T00:00:00Z',source_id:'afad-earthquake',source_record_id:'afad-1',value:{province:'Sivas',location:'Merkez'},geometry:{type:'Point',coordinates:[37,39]}}],new Map([['afad-1',{assessment:'partial',findings:['missing_coordinates','source_quality_not_verified']}]]));
 assert.ok(csv.startsWith('\uFEFF'));
 assert.ok(csv.includes('\r\n'));
 assert.match(csv,/"Kısmi"/);
 assert.match(csv,/"Koordinat eksik · Kaynak durumu doğrulanmamış"/);
 assert.doesNotMatch(csv,/\\uFEFF|\\r\\n/);
});
test('quality CSV neutralizes spreadsheet formulas and labels missing assessments',()=>{
 const {buildQualityCsv}=require('../earth-watch-export.js');
 const csv=buildQualityCsv([{source_record_id:'=cmd',value:{province:'  @SUM(1,1)'}}],new Map());
 assert.match(csv,/"'=cmd"/);
 assert.match(csv,/"'  @SUM\(1,1\)"/);
 assert.match(csv,/"Değerlendirme dışı"/);
});

test('quality filter selects matching assessments and treats missing reports as unassessed',()=>{
 const {filterQualityItems}=require('../earth-watch-export.js');
 const items=[
  {source_record_id:'complete-1'},
  {source_record_id:'partial-1'},
  {source_record_id:'invalid-1'},
  {source_record_id:'missing-1'},
  {source_record_id:'empty-id'}
 ];
 const quality=new Map([
  ['complete-1',{assessment:'complete'}],
  ['partial-1',{assessment:'partial'}],
  ['invalid-1',{assessment:'invalid'}]
 ]);
 assert.deepEqual(filterQualityItems(items,quality,'complete'),[items[0]]);
 assert.deepEqual(filterQualityItems(items,quality,'partial'),[items[1]]);
 assert.deepEqual(filterQualityItems(items,quality,'invalid'),[items[2]]);
 assert.deepEqual(filterQualityItems(items,quality,'unassessed'),[items[3],items[4]]);
 assert.deepEqual(filterQualityItems(items,quality,'all'),items);
});
test('quality filter rejects unsupported filter values',()=>{
 const {filterQualityItems}=require('../earth-watch-export.js');
 assert.throws(()=>filterQualityItems([],new Map(),'unknown'),/Unknown quality filter/);
});
