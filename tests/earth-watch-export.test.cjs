const test=require('node:test');
const assert=require('node:assert/strict');
const {buildCsv}=require('../earth-watch-export.js');
test('UTF-8 BOM, Turkish text, delimiters and quotes',()=>{const csv=buildCsv([{observed_at:'2026-12-18T00:00:00Z',value:{magnitude:4.2,province:'Sivas',location:'Merkez; Çarşı "A"'},geometry:{coordinates:[37,39.7]}}]);assert.ok(csv.startsWith('\\uFEFF'));assert.match(csv,/"Sivas"/);assert.match(csv,/"Merkez; Çarşı ""A"""/);assert.match(csv,/"39.7";"37"/);});
test('spreadsheet formula injection is neutralized in text fields',()=>{const csv=buildCsv([{value:{province:'=HYPERLINK("https://bad.example")',location:'  @SUM(1,1)'},source_record_id:'+cmd'}]);assert.match(csv,/"'=HYPERLINK/);assert.match(csv,/"'  @SUM/);assert.match(csv,/"'+cmd"/);});
test('numeric negative coordinates and missing values are preserved',()=>{const csv=buildCsv([{value:{magnitude:2.1},geometry:{coordinates:[-35.2,0]}}]);assert.match(csv,/"0";"-35.2"/);assert.match(csv,/"2.1"/);assert.match(csv,/"unverified"/);});
test('empty result exports header only',()=>{const csv=buildCsv([]);assert.equal(csv.split('\\r\\n').length,1);assert.match(csv,/Tarih \(UTC\)/);});
