// Run with node tests/widget-actions.cjs. Simulate the action and normal render separately.
const assert=require("node:assert/strict")
const fs=require("node:fs")
const code=fs.readFileSync("scriptable/StockDashboard.js","utf8")
const fixture=JSON.parse(fs.readFileSync("dashboard.json"))
const store=new Map()
const fm={documentsDirectory:()=>"docs",joinPath:(a,b)=>a+"/"+b,
  readString:key=>store.get(key),writeString:(key,value)=>store.set(key,value)}
let buttons,links,labels,rendered,requests=0
class Stack{
  addStack(){return new Stack()}
  addText(text){labels.push(text);return {}}
  addButton(title,{id}){assert(id&&!buttons.has(id));buttons.set(id,title)}
  set url(value){links.push(value);this.link=value}
  get url(){return this.link}
  layoutVertically(){} layoutHorizontally(){} centerAlignContent(){} addSpacer(){} setPadding(){}
}
class Request{
  constructor(url){this.url=url}
  async loadJSON(){requests++;return this.url.includes("dashboard.json")?structuredClone(fixture):null}
}
const api={FileManager:{local:()=>fm},ListWidget:Stack,Request,Size:class{},Color:class{},
  Font:{boldSystemFont(){},systemFont(){}},LinearGradient:class{},
  Script:{name:()=>"StockDashboard",complete(){},setWidget(){rendered=true}}}
const execute=new (async()=>{}).constructor("args","config",...Object.keys(api),code)
async function render(id){
  rendered=false;buttons=new Map();links=[];labels=[]
  await execute({widgetAction:id?{id}:null,queryParameters:{}},{runsInWidget:!id,widgetFamily:"extraLargePortrait"},...Object.values(api))
  assert.equal(rendered,!id)
  assert(!links.some(u=>u.startsWith("scriptable:")))
}
async function tap(id){
  assert(buttons.has(id))
  const before=requests
  await render(id)
  await render()
  if(id!=="refresh")assert.equal(requests,before)
  else assert(requests>before)
}
;(async()=>{
  await render()
  for(const id of ["market","econ","GOOGL","AMZN","NVDA","SPCX"]){
    await tap(id)
    assert(buttons.has("home"))
    assert(labels.includes(id==="market"?"시장 시황":id==="econ"?"경제지표":id))
    if(id==="market")assert(labels.includes("▲ 상승 요인"))
    if(id==="econ")assert(fixture.econ.every(e=>labels.includes(e.name)))
    if(id.length>=4&&id===id.toUpperCase()){
      const news=fixture.news.filter(n=>n.t===id).slice(0,5)
      assert(news.every(n=>labels.includes(n.title)))
      assert.deepEqual(links,news.map(n=>n.url).filter(u=>/^https:\/\//.test(u)))
    }
    await tap("home")
    assert(buttons.has("market"))
  }
  await tap("refresh")
  assert(buttons.has("econ"))
  console.log("Passed: six pages, article links, back, refresh")
})()
