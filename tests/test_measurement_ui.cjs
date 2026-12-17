// Exercise the offline UI handlers without external packages or a browser.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const elements=new Map();
function context(){return {drawImage(){},createImageData(w,h){return {data:new Uint8ClampedArray(w*h*4)}},putImageData(){},getImageData(x,y,w,h){return {data:new Uint8ClampedArray(w*h*4)}},beginPath(){},moveTo(){},lineTo(){},fillText(){},stroke(){}}}
function element(tag='div'){return {value:'',textContent:'',children:[],width:2,height:2,append(...items){this.children.push(...items);if(tag==='select'&&this.value===''&&items.length)this.value=items[0].value},replaceChildren(){this.children=[]},getContext:context,getBoundingClientRect(){return {left:0,top:0,width:2,height:2}},click(){if(this.onclick)this.onclick({})}}}
for(const id of ['image','frame','source','points','known','tolerance','calibration','kind','name','truth','results','auto-results','auto-message','message','undo','clear','calibrate','add','save','report'])elements.set(id,element(id==='frame'||id==='kind'?'select':'div'));
elements.get('kind').value='distance';elements.get('tolerance').value='0';
const xyz=new Float32Array([0,0,1,3,0,1,0,4,1,3,4,1]);
const payload={schema_version:1,scene_id:'fixture',automatic:{results:[{id:'fixture_door',name:'Doorway fixture',status:'CANDIDATE',width_relative:.82,single_view:true,observations:[]}]},frames:[{width:2,height:2,source:'fixture',image:'',xyz:Buffer.from(xyz.buffer).toString('base64'),valid:Buffer.from([1,1,1,0]).toString('base64')}]};
const sandbox={document:{getElementById:id=>elements.get(id),createElement:element},Image:class{constructor(){this.complete=true;this.naturalWidth=2}},Uint8Array,DataView,Float32Array,Math,Number,JSON,Error,Blob,URL,setTimeout,atob:s=>Buffer.from(s,'base64').toString('binary')};
vm.createContext(sandbox);
const script=fs.readFileSync('measurement_template.html','utf8').split('<script>')[1].split('</script>')[0].replace('/*MEASUREMENT_DATA*/',JSON.stringify(payload));
vm.runInContext(script,sandbox);
function click(x,y){elements.get('image').onclick({clientX:x+.1,clientY:y+.1})}
function run(code){return vm.runInContext(code,sandbox)}
assert.equal(run('automaticResults()[0].status'),'NOT ASSESSABLE');
click(1,1);assert.match(elements.get('message').textContent,/excluded/);assert.equal(run('picks.length'),0);
click(0,0);click(0,1);elements.get('add').click();assert.equal(run('measurements.length'),1);assert.equal(run('result(measurements[0]).status'),'NOT ASSESSABLE');
click(0,0);click(1,0);elements.get('known').value='6';elements.get('calibrate').click();assert.equal(run('scale()'),2);assert.equal(run('automaticResults()[0].width_m'),1.64);assert.equal(run('automaticResults()[0].status'),'ESTIMATED');assert.equal(run('result(measurements[0]).value'),8);
assert.equal(elements.get('results').children[0].children[1].textContent,'8.0000 m');
click(1,0);click(0,0);elements.get('truth').value='6';elements.get('add').click();assert.match(elements.get('message').textContent,/different dimension/);assert.equal(run('measurements.length'),1);
elements.get('clear').click();elements.get('kind').value='angle';elements.get('truth').value='90';click(1,0);click(0,0);click(0,1);elements.get('add').click();assert.equal(run('result(measurements[1]).value'),90);assert.equal(run('result(measurements[1]).absolute_error'),0);
console.log('UI handlers passed: excluded pixel, uncalibrated distance, calibration, validation rejection, angle, result rendering.');
