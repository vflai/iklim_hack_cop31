S2_MEDIAN = """//VERSION=3
function setup() {
  return {input: [{bands: ["B02","B03","B04","B08","B11","B12","SCL"], units: ["REFLECTANCE","REFLECTANCE","REFLECTANCE","REFLECTANCE","REFLECTANCE","REFLECTANCE","DN"]}],
          output: {bands: 7, sampleType: "FLOAT32"}, mosaicking: "ORBIT"};
}
function med(a){ a.sort(function(x,y){return x-y}); var n=a.length; return n%2? a[(n-1)/2] : (a[n/2-1]+a[n/2])/2; }
function evaluatePixel(samples) {
  var b=[[],[],[],[],[],[]], n=0;
  for (var i=0;i<samples.length;i++){
    var s=samples[i], c=s.SCL;
    if (c==3||c==8||c==9||c==10||c==11||c==0||c==1) continue;
    b[0].push(s.B02); b[1].push(s.B03); b[2].push(s.B04); b[3].push(s.B08); b[4].push(s.B11); b[5].push(s.B12); n++;
  }
  if (n==0) return [NaN,NaN,NaN,NaN,NaN,NaN,0];
  return [med(b[0]),med(b[1]),med(b[2]),med(b[3]),med(b[4]),med(b[5]),n];
}
"""

LANDSAT_BT = """//VERSION=3
function setup() {
  return {input: [{bands: ["B10","BQA"], units: ["BRIGHTNESS_TEMPERATURE","DN"]}],
          output: {bands: 2, sampleType: "FLOAT32"}, mosaicking: "ORBIT"};
}
function med(a){ a.sort(function(x,y){return x-y}); var n=a.length; return n%2? a[(n-1)/2] : (a[n/2-1]+a[n/2])/2; }
function evaluatePixel(samples) {
  var v=[];
  for (var i=0;i<samples.length;i++){
    var s=samples[i];
    var q=s.BQA; if (((q>>4)&1)==1 || ((q>>5)&3)==3 || ((q>>7)&3)==3 || ((q>>11)&3)==3) continue;
    if (s.B10>0) v.push(s.B10);
  }
  if (v.length==0) return [NaN,0];
  return [med(v), v.length];
}
"""

DEM = """//VERSION=3
function setup(){ return {input:[{bands:["DEM"]}], output:{bands:1, sampleType:"FLOAT32"}}; }
function evaluatePixel(s){ return [s.DEM]; }
"""
