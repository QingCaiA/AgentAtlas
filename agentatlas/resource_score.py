"""Score an offline set of labels. Standard library, no model or network."""
import json,sys
from pathlib import Path
from collections import Counter

def load(file):
    data={}
    for no,line in enumerate(Path(file).read_text("utf-8-sig").splitlines(),1):
        if not line.strip():continue
        row=json.loads(line)
        if not isinstance(row,dict) or not isinstance(row.get("id"),str) or row["id"] in data:
            raise ValueError(f"编号无效或重复，行 {no}")
        data[row["id"]]=row
    return data

def evaluate(gold,pred):
    if not gold or set(gold)!=set(pred):
        raise ValueError(f"漏答 {len(gold.keys()-pred.keys())}，多答 {len(pred.keys()-gold.keys())}")
    groups=Counter()
    correct=Counter()
    for i,r in gold.items():
        label=pred[i].get("label")
        if not isinstance(label,str) or label not in r["labels"]:
            raise ValueError("非法标签 "+i)
        groups[r["type"]]+=1
        correct[r["type"]]+=int(label==r["label"])
    return {k:dict(correct=correct[k],items=n) for k,n in sorted(groups.items())}

if __name__=='__main__':
    if len(sys.argv)!=2:sys.exit("python score.py predictions.jsonl")
    try:
        print(json.dumps(evaluate(load(Path(__file__).with_name("key.jsonl")),load(sys.argv[1])),ensure_ascii=False,indent=2))
    except (ValueError,KeyError,OSError) as e:sys.exit(str(e))
