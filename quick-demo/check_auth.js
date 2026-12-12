// Offline account-data tests; no real users or email messages are created.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const controls=new Map();const el=k=>{if(!controls.has(k))controls.set(k,{value:'en'});return controls.get(k)};
const calls=[];
function table(name){return {upsert:async(row,options)=>{calls.push({name,op:'upsert',row,options});return {error:null}},delete:()=>{const filters=[];const chain={eq:(k,v)=>{filters.push([k,v]);return chain},then:(resolve)=>{calls.push({name,op:'delete',filters});return Promise.resolve({error:null}).then(resolve)}};return chain}}}
const ctx={fetch:async()=>({json:async()=>({})}),URLSearchParams,location:{hash:''},el,window:{},dbClient:{from:table,auth:{getSession:async()=>({data:{session:{access_token:'signed-token'}}})}},activeUser:{id:'user-a'},cloudReady:true,fields:['education','state'],profile:{education:'BE',state:'Karnataka'},saved:new Map(),safeLink:s=>s.startsWith('https://')?s:null,toast:message=>{throw Error(message)},setTimeout,clearTimeout,console};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(__dirname+'/auth.js','utf8').replace('initAuth();',''),ctx);
(async()=>{
 await ctx.queueCloudProfile();await vm.runInContext('profileSaveChain',ctx);
 assert.equal(calls[0].row.user_id,'user-a');assert.equal(calls[0].row.education,'BE');
 const card={name:'Scheme A',provider:'Provider',applyLink:'https://example.gov.in/apply'};
 await ctx.toggleCloudSaved(card);assert(ctx.saved.has(card.name));assert.equal(calls[1].row.user_id,'user-a');
 await ctx.toggleCloudSaved(card);assert(!ctx.saved.has(card.name));assert(calls[2].filters.some(([k,v])=>k==='user_id'&&v==='user-a'));
 assert.equal((await ctx.cloudAuthHeaders()).Authorization,'Bearer signed-token');
 ctx.cloudReady=false;await assert.rejects(ctx.toggleCloudSaved(card),/sign in/);
 ctx.dbClient.auth.getSession=async()=>({data:{session:null}});await assert.rejects(ctx.cloudAuthHeaders(),/sign in/);
 console.log('Account profile/save/remove/token checks passed.');
})().catch(error=>{console.error(error);process.exitCode=1});
