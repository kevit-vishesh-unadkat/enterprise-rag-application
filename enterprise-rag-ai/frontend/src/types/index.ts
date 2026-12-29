export type Config={mode:'dense'|'sparse'|'hybrid';top_k:number;final_top_n:number;rewrite:boolean;metadata_filtering:boolean;rerank:boolean};
export type Filters=Record<string,string|number>;
export type Message={role:'user'|'assistant';content:string};
export type Chunk={chunk_id:string;document_id:string;file_name:string;file_type:string;content:string;department?:string;category?:string;section?:string;version?:string;page_number?:number;sheet_name?:string;row_number?:number;row_end?:number;extraction_method:string;retrieval_rank?:number;retrieval_score?:number;dense_rank?:number;dense_score?:number;sparse_rank?:number;sparse_score?:number;rerank_rank?:number;rerank_score?:number};
export type Result={answer:string;rewritten_query:string;keywords:string[];filters:Filters;retrieved:Chunk[];context:Chunk[];citations:Chunk[];insufficient_evidence:boolean;latency_ms:Record<string,number>;token_usage:Record<string,number>;estimated_cost_usd:number|null;warnings:string[]};
export type Doc={document_id:string;file_name:string;file_type:string;metadata:Record<string,string|null>;status:string;chunk_count:number;error:string|null;size_bytes:number};
export type UploadResult={file_name:string;status:string;error?:string;document?:Doc};
