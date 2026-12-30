"""Self-contained end-to-end check. Never access user accounts or a remote model."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.pop("FIXIN_DATABASE_URL", None)
binary = Path.home() / "Library/Caches/Fixin/fixin-apple"
os.environ["FIXIN_APPLE_BIN"] = str(binary)
os.environ["FIXIN_PROVIDER"] = "apple" if binary.exists() else "off"


def check_assets(client, info, records):
    """Check the public source links and any optional files actually installed."""
    documents = {}
    for row in records:
        if row.get("image"):
            response = client.get(row["image"])
            assert response.status_code == 200 and response.headers["content-type"].startswith("image/")
        if row["kind"] != "manual":
            continue
        key = row.get("document", row["instrument"])
        assert row["source_url"].startswith("https://") and row["pdf_page"] >= 1
        installed = (ROOT / "data/manuals" / (key + ".pdf")).is_file()
        assert row["local_pdf"] == installed
        documents[key] = installed
        if key in info["pages"]:
            assert installed and row["pdf_page"] <= info["pages"][key]
    assert len(documents) == info["counts"]["manuals"] + info["counts"]["guides"] == 6
    assert sum(bool(r.get("image")) for r in records) == info["counts"]["images"]
    for key, installed in documents.items():
        response = client.get("/manuals/" + key + ".pdf")
        if installed:
            assert response.status_code == 200 and response.content.startswith(b"%PDF")
        else:
            assert response.status_code == 404
    response = client.get("/api/manuals/search", params={"q": "probe compensation", "instrument": "scope"})
    assert response.status_code == 200
    matches = response.json()["matches"]
    assert bool(matches) == ("scope" in info["pages"])
    assert all(m["document"] == "scope" and 1 <= m["page"] <= info["pages"]["scope"] for m in matches)


def run():
    from fixin.main import app
    with TestClient(app, base_url="http://127.0.0.1:8877") as client:
        info = client.get("/api/info").json()
        print(info, flush=True)
        records = client.get("/api/library").json()["records"]
        assert len({r["id"] for r in records}) == len(records)
        check_assets(client, info, records)
        for key, model, question, extra in [
            ("awg","Tektronix AWG5000 / 7000","发生器设为 2 Vpp，示波器却读到 4 Vpp，为什么？",{"setup":"yes","load":"high"}),
            ("scope","Tektronix TBS1000B","换成 10X 探头后，为什么电压读数相差十倍？",{}),
            ("dmm","Keithley DMM6500","万用表无法识别 U 盘，怎么检查？",{}),
            ("hall","TeachSpin HE1-A","标定前两个通道的零点不同，怎么处理？",{}),
            ("michelson","PASCO OS-9255A","干涉条纹持续晃动，如何排查？",{}),
            ("hall","DH4512NJ","四次换向怎么计算霍尔电压？",{"origin":"simulation"}),
        ]:
            result = client.post("/api/ask", json=dict(instrument=key,model=model,question=question,**extra)).json()
            print(key,result["mode"],result["kind"],result["title"],flush=True)
            assert result["kind"] == "guide" and result["body"] == result["sources"][0]["answer"]
        example = next(r for r in records if r["kind"]=="case" and r["model"]=="NI PXI-5412")
        query = {k:example[k] for k in ("instrument","model","question")}
        comparison = client.post("/api/ask",json=query).json()
        assert comparison["kind"]=="comparison" and comparison["sources"][0]["id"]==example["id"]
        client.post("/api/register",json={"name":"QA","password":str(uuid4())}).raise_for_status()
        question = dict(instrument="scope",model="FixinTest71",question="如何解决测试配置丢失？")
        raw = "条件：测试台运行 1.0 版。\n尝试：重启无效。\n修复：恢复本地测试配置后正常。\n复测：重开 3 次均正常。"
        ticket = client.post("/api/tickets",json={**question,"request_id":str(uuid4()),"transcript":raw,"share":True}).json()["ticket"]
        print("Auto draft",ticket["draft"],flush=True)
        url = "/api/tickets/" + ticket["id"]
        assert client.post("/api/ask",json=question).json()["kind"] == "refer"
        reviewed = client.post(url+"/review",json={"action":"approve","revision":ticket["revision"]}).json()["ticket"]
        answer = client.post("/api/ask",json=question).json()
        print("Shared case",answer["mode"],answer["title"],flush=True)
        assert answer["kind"] == "guide" and answer["body"] == reviewed["draft"]["solution"]
        client.post(url+"/review",json={"action":"withdraw","revision":reviewed["revision"],"reason":"test"}).raise_for_status()
        assert client.post("/api/ask",json=question).json()["kind"] == "refer"
        print("OK")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="fixin-smoke-") as temp:
        os.environ["FIXIN_DATA_DIR"] = temp
        run()
