import json
from hashlib import sha256
from uuid import uuid5,NAMESPACE_URL
from pathlib import Path
from .schemas import GoldenItem

ROOT=Path(__file__).resolve().parents[2]/"data"/"evaluation"
FILES={"sample":"golden_dataset.jsonl","complex":"complex_golden_dataset.jsonl","phase4":"phase4_golden_dataset.jsonl"}
PROBES={"visual_only","full_table_aggregate"}

def load(suite,include_probes=False):
    path=ROOT/FILES[suite]
    items=[GoldenItem.model_validate_json(line) for line in path.read_text().splitlines() if line.strip()]
    return [item for item in items if suite=="phase4" or include_probes or item.category not in PROBES]

def publish(client,suite,items):
    # Synthetic golden records only; dataset version follows exact canonical input.
    digest=sha256("".join(i.model_dump_json() for i in items).encode()).hexdigest()[:12]
    name=f"enterprise-rag-{suite}-{digest}"
    client.create_dataset(name=name,description="Versioned synthetic enterprise RAG reference selectors")
    ids=set()
    for item in items:
        identifier=str(uuid5(NAMESPACE_URL,f"{name}/{item.id}"))
        client.create_dataset_item(dataset_name=name,id=identifier,
            input={"question":item.question,"history":item.history},
            expected_output=item.expected,metadata=item.model_dump(exclude={"question","expected","history"}))
        ids.add(identifier)
    return name,[i for i in client.get_dataset(name).items if i.id in ids]
