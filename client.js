import {textToImage,textToVideo} from "@huggingface/inference";
import {marked} from "marked";
import DOMPurify from "dompurify";
import {profiles,mediaModels,converse,instructions,context} from "./models.js";
export {profiles,mediaModels};
export const markdown=text=>DOMPurify.sanitize(marked.parse(String(text),{breaks:true}),{ALLOWED_TAGS:["p","br","strong","em","ul","ol","li","blockquote","pre","code","h1","h2","h3","h4","hr","table","thead","tbody","tr","th","td","a","del"],ALLOWED_ATTR:["href","title","class"],ALLOWED_URI_REGEXP:/^https?:\/\//i});
let token="",engine;
export function disconnect(){token="";engine?.interruptGenerate()}
export const connected=()=>!!token;
export function connect(value){if(!/^hf_[A-Za-z0-9]{12,}$/.test(value))throw Error("Formato del token non valido.");token=value}
function failure(status){
 if([401,403].includes(status))return "Verifica il token Hugging Face e il permesso Inference Providers.";
 if(status===402)return "Crediti Hugging Face insufficienti.";
 if(status===429)return "Limite del provider raggiunto. Attendi prima di riprovare.";
 if([400,413,422].includes(status))return "Richiesta non accettata. Riduci il testo o cambia modello.";
 return "Servizio temporaneamente non disponibile. Riprova o cambia modello.";
}
async function cloud(body,signal){
 const res=await fetch("https://router.huggingface.co/v1/chat/completions",{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},body:JSON.stringify(body),signal,redirect:"error"});
 if(!res.ok)throw Error(failure(res.status));
 const choice=(await res.json()).choices?.[0];
 const answer=choice?.message?.content?.trim();
 if(!answer)throw Error("Nessuna risposta completa. Riprova con una richiesta più breve.");
 return answer+(choice.finish_reason==="length"?"\n\n*Limite di risposta raggiunto. Chiedi di continuare.*":"");
}
export async function generate(options){
 const {mode,key,language,history,progress,signal}=options;
 if(mode==="local"){
  if(!navigator.gpu||!await navigator.gpu.requestAdapter())throw Error("WebGPU non disponibile. Usa un browser compatibile o collega Hugging Face.");
  const rows=context(history,3900);
  if(!engine){
   const {CreateMLCEngine}=await import("@mlc-ai/web-llm");
   signal.throwIfAborted();
   engine=await CreateMLCEngine("Qwen3-1.7B-q4f32_1-MLC",{initProgressCallback:r=>{if(!signal.aborted)progress("Scaricamento locale · "+Math.round(r.progress*100)+"%")}},{context_window_size:4096});
  }
  signal.throwIfAborted();progress("Qwen 3 · dispositivo");
  const stop=()=>engine.interruptGenerate();
  signal.addEventListener("abort",stop,{once:true});
  try{
   const r=await engine.chat.completions.create({messages:[{role:"system",content:instructions(profiles[key],language)},...rows],max_tokens:1100,extra_body:{enable_thinking:false}});
   return {text:r.choices[0].message.content};
  }finally{signal.removeEventListener("abort",stop)}
 }
 if(!token)throw Error("Collega Hugging Face per usare il cloud.");
 if(mode==="chat")return converse({...options,call:cloud});
 const video=mode==="video";
 progress(video?"Wan · generazione video":"FLUX · generazione immagine");
 try{
  const args={accessToken:token,model:mediaModels[mode],provider:"fal-ai",inputs:history.at(-1).text};
  const blob=await (video?textToVideo:textToImage)(args,{signal});
  if(!blob?.size||!(video?/^video\/(mp4|webm)/:/^image\/(png|jpeg|webp)/).test(blob.type))throw Error();
  return {blob,text:video?"Video generato":"Immagine generata"};
 }catch(e){throw Error(failure(e.response?.status??e.httpResponse?.status))}
}
