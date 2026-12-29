import {useEffect,useState} from 'react';
import Chat from './pages/Chat';
import Documents from './pages/Documents';
import Settings from './pages/Settings';
import {api} from './services/api';
export default function App(){
 const [page,setPage]=useState('Chat');const [status,setStatus]=useState('Checking backend…');
 useEffect(()=>{api<{status:string;qdrant:string;openai_key_configured:boolean}>('/health').then(h=>setStatus(h.status==='ok'?'Backend connected':`Qdrant: ${h.qdrant} · API key: ${h.openai_key_configured?'set':'missing'}`)).catch(()=>setStatus('Backend offline'))},[]);
 return <div className="layout"><aside><div className="brand"><span className="mark">ER</span><div>EnterpriseRAG <small>AI knowledge workspace</small></div></div><nav>{['Chat','Documents','Settings'].map(p=><button key={p} className={p===page?'active':''} onClick={()=>setPage(p)}>{p}</button>)}</nav><footer>{status}</footer></aside><main><div hidden={page!=='Chat'}><Chat active={page==='Chat'}/></div><div hidden={page!=='Documents'}>{page==='Documents'&&<Documents/>}</div><div hidden={page!=='Settings'}>{page==='Settings'&&<Settings/>}</div></main></div>
}
