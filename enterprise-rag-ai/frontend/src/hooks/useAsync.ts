import {useState} from 'react';
export function useAsync(){const [busy,setBusy]=useState(false);const [error,setError]=useState('');async function run(fn:()=>Promise<void>){setBusy(true);setError('');try{await fn()}catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}}return {busy,error,run};}
