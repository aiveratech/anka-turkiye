(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 root.ANKA_IMAGERY_COMPARE=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 function parseDate(value){
  if(typeof value!=='string'||!/^\\d{4}-\\d{2}-\\d{2}$/.test(value))return null;
  const time=Date.parse(value+'T00:00:00Z');
  if(!Number.isFinite(time))return null;
  const date=new Date(time);
  return date.toISOString().slice(0,10)===value?time:null;
 }
 function validateDatePair(dateA,dateB,minDate,maxDate){
  const a=parseDate(dateA),b=parseDate(dateB),min=parseDate(minDate),max=parseDate(maxDate);
  if(a===null||b===null||min===null||max===null||min>max)return {valid:false,reason:'invalid-date'};
  if(a<min||a>max||b<min||b>max)return {valid:false,reason:'out-of-range'};
  if(a===b)return {valid:false,reason:'same-date'};
  return {valid:true,daysApart:Math.abs(b-a)/86400000,earlier:a<b?'A':'B'};
 }
 return {parseDate,validateDatePair};
});
