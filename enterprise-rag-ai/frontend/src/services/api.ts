export async function api<T>(path:string, init:RequestInit={}):Promise<T>{
 const response=await fetch('/api'+path,init);
 if(!response.ok){let message=response.statusText;try{const data=await response.json();message=typeof data.detail==='string'?data.detail:JSON.stringify(data.detail)}catch{}throw new Error(message)}
 return response.json() as Promise<T>;
}
export const json=(data:unknown,method='POST'):RequestInit=>({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
