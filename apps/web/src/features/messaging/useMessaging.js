import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api.js";

export const pathFor = id => "/conversations/" + id;
export const mediaKind = mime => mime.startsWith("image/") ? "image" : mime.startsWith("video/") ? "video" : mime.startsWith("audio/") ? "voice" : "file";
const adaptFile = f => ({ id:f.id, name:f.name, mime:f.mime_type, size:f.size_bytes, kind:mediaKind(f.mime_type) });
export const adaptMessage = m => ({
  id:m.id, t:m.created_at, from:m.kind==="system"?"system":m.mine?"mine":"other",
  by:m.sender_name || m.sender_label || "System", label:m.role_label || m.sender_label || "", text:m.deleted_at?"Message deleted":m.body||"",
  kind:m.attachments?.length?mediaKind(m.attachments[0].mime_type):"text",
  media:m.attachments?.length?adaptFile(m.attachments[0]):null, attachments:(m.attachments||[]).map(adaptFile),
  pinned:!!m.pinned_at, deleted:!!m.deleted_at, edited:!!m.edited_at, mine:m.mine, replyTo:m.reply_to_message_id,
  reactions:m.reactions||[], clientId:m.client_id,
});
const merge = (a,b) => [...new Map([...a,...b].map(m=>[m.id,m])).values()].sort((x,y)=>x.t.localeCompare(y.t)||x.id.localeCompare(y.id));

// Short, non-overlapping requests; pause hidden tabs and back off on errors.
function usePoll(task, delay, enabled=true) {
  useEffect(()=>{
    if(!enabled)return;
    let dead=false,timer,active=false,failures=0;
    const run=async()=>{
      clearTimeout(timer);
      if(dead||active||document.hidden)return;
      active=true;
      try{const ok=await task();failures=ok===false?failures+1:0;}
      catch{failures++;}
      finally{
        active=false;
        if(!dead&&!document.hidden)timer=setTimeout(run,Math.min(60000,delay*2**Math.min(failures,4)));
      }
    };
    const visibility=()=>{clearTimeout(timer);if(!document.hidden)run();};
    run();document.addEventListener("visibilitychange",visibility);
    return()=>{dead=true;clearTimeout(timer);document.removeEventListener("visibilitychange",visibility);};
  },[task,delay,enabled]);
}
const rejected=e=>[401,403,404].includes(e.status);

export function useInbox() {
  const [data,setData]=useState(null), [error,setError]=useState(""), [loading,setLoading]=useState(true), [online,setOnline]=useState(false), [revision,setRevision]=useState(0);
  const flight=useRef(null), last=useRef(""), alive=useRef(false);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
  const fetchList=useCallback(async()=>{
    try {
      const result=await api("/conversations");
      if(alive.current){
        const signature=JSON.stringify(result);
        if(signature!==last.current){last.current=signature;setData(result);setRevision(x=>x+1);}
        setError("");setOnline(true);
      }
      return true;
    }catch(e){
      if(alive.current){setOnline(false);setError(e.message);if(rejected(e)||!e.status&&!last.current){last.current="";setData(null);}}
      return false;
    }finally{if(alive.current)setLoading(false);}
  },[]);
  const poll=useCallback(()=>{
    if(!flight.current)flight.current=fetchList().finally(()=>{flight.current=null;});
    return flight.current;
  },[fetchList]);
  const refresh=useCallback(async()=>{if(flight.current)await flight.current;return poll();},[poll]);
  usePoll(poll,15000);
  return {data,error,loading,online,revision,refresh};
}

export function useThread(id, refreshList,mobileSelected) {
  const p=pathFor(id);
  const [messages,setMessages]=useState([]),[pinned,setPinned]=useState([]),[participants,setParticipants]=useState([]),[typing,setTyping]=useState(false),[cursor,setCursor]=useState(null),[error,setError]=useState(""),[loading,setLoading]=useState(true);
  const [notes,setNotes]=useState([]),[notesOpen,setNotesOpen]=useState(false),[historyRevision,setHistoryRevision]=useState(0);
  const read=useRef(null),alive=useRef(false),flight=useRef(null),pages=useRef(1),lastTyped=useRef(0),version=useRef(null),lastFull=useRef(0),latest=useRef(null),mobile=useRef(mobileSelected);
  mobile.current=mobileSelected;
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
  const sync=useCallback(async(force=false)=>{
    try{
      // Full reconciliation periodically also handles changes not represented in the
      // outbox (e.g. file moderation) and concurrent out-of-order event commits.
      const full=force||version.current===null||Date.now()-lastFull.current>=60000;
      const d=await api(p+"/sync"+(full?"":"?after="+version.current));
      if(!alive.current)return false;
      if(d.history){
        let all=d.history.messages.map(adaptMessage), next=d.history.next_cursor;
        for(let i=1;i<pages.current&&next;i++){const older=await api(p+"/messages?limit=100&before="+next);all=merge(all,older.messages.map(adaptMessage));next=older.next_cursor;}
        if(!alive.current)return false;
        setMessages(all);setCursor(next);setPinned(d.pinned.map(adaptMessage));
        latest.current=d.history.messages.at(-1);
        lastFull.current=Date.now();
        if(version.current!==d.revision)setHistoryRevision(x=>x+1);
        version.current=d.revision;
      }
      setParticipants(d.participants);setTyping(d.typing);setError("");
      const last=latest.current;
      if(last&&!document.hidden&&(mobile.current||!window.matchMedia("(max-width: 767px)").matches)){
        const marker=last.id+"read";
        if(read.current!==marker){read.current=marker;api(p+"/read","POST",{message_id:last.id,kind:"read"}).then(refreshList).catch(()=>{read.current=null;});}
      }
      return true;
    }catch(e){
      if(alive.current){setError(e.message);setTyping(false);if(rejected(e)){setMessages([]);setPinned([]);setParticipants([]);setNotes([]);setCursor(null);version.current=null;latest.current=null;read.current=null;}}
      return false;
    }finally{if(alive.current)setLoading(false);}
  },[p,refreshList]);
  const poll=useCallback((force=false)=>{
    if(!flight.current)flight.current=sync(force).finally(()=>{flight.current=null;});
    return flight.current;
  },[sync]);
  const refresh=useCallback(async()=>{if(flight.current)await flight.current;if(alive.current)return poll(true);},[poll]);
  usePoll(poll,5000);
  // Conversation list changes are not themselves a reason to reload history.
  const refreshNotes=useCallback(async()=>{try {const rows=await api(p+"/notes");if(alive.current)setNotes(rows.map(n=>({id:n.id,by:n.full_name,text:n.body})).reverse());return true;}catch(e){if(alive.current){if(rejected(e))setNotes([]);setError(e.message);}return false;}},[p]);
  usePoll(refreshNotes,15000,notesOpen);
  const older=()=>{if(cursor){pages.current++;refresh();}};
  const ensureMessage=async m=>{
    if(messages.some(x=>x.id===m.id))return;
    if(flight.current)await flight.current;
    let next=cursor;let additions=[];
    try{while(next&&alive.current){const d=await api(p+"/messages?limit=100&before="+next);pages.current++;additions.push(...d.messages.map(adaptMessage));next=d.next_cursor;if(additions.some(x=>x.id===m.id))break;}if(alive.current){setMessages(old=>merge(old,additions));setCursor(next);}}catch(e){setError(e.message);}
  };
  const action=async (url,method,body)=>{await api(url,method,body);await refresh();refreshList();};
  const send=async(payload)=>{await api(p+"/messages","POST",payload);await refresh();refreshList();};
  const note=async body=>{await api(p+"/notes","POST",{body});await refreshNotes();};
  const type=()=>{if(Date.now()-lastTyped.current>4000){lastTyped.current=Date.now();api(p+"/typing","POST",{active:true}).catch(()=>{});}};
  return {messages,pinned,participants,typing,cursor,error,loading,notes,setNotesOpen,older,ensureMessage,action,send,note,type,refresh,historyRevision};
}

export async function uploadFile(threadId,file,signal) {
  const mime=(file.type||"application/octet-stream").split(";")[0];
  const up=await api(pathFor(threadId)+"/attachments/upload-url","POST",{filename:file.name,mime_type:mime,size_bytes:file.size},signal);
  const result=await fetch(up.url,{method:"PUT",headers:{"Content-Type":up.content_type},body:file,signal});
  if(!result.ok)throw Error("File upload failed");
  const completed=await api("/attachments/"+up.id+"/complete","POST",{},signal);
  return {id:up.id,status:completed.status};
}
export async function attachmentStatus(id,signal){return (await api("/attachments/"+id+"/status","GET",undefined,signal)).status;}
export async function attachmentURL(id,inline=false){return (await api("/attachments/"+id+"/download-url"+(inline?"?inline=true":""))).url;}
