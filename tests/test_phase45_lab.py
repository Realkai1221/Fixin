"""Cross-module checks against a disposable, seeded Fixin installation."""

from contextlib import closing, contextmanager
from secrets import token_urlsafe

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event

ORIGIN = "http://127.0.0.1:8877"


@contextmanager
def lab(tmp_path, monkeypatch):
    """Run startup exactly once and issue independent sessions through the real API."""
    url = f"sqlite:///{tmp_path / 'lab.sqlite3'}"
    monkeypatch.setenv("FIXIN_DATABASE_URL", url)
    monkeypatch.setenv("FIXIN_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("FIXIN_PROVIDER", "off")
    from fixin import db, main

    engine = create_engine(url)

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    # main.lifespan and db.get_db both hold references to the imported engine.
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(db, "engine", engine)
    password = token_urlsafe(24)

    def client(index):
        return TestClient(main.app, base_url=ORIGIN, headers={"Origin": ORIGIN},
                          client=(f"127.0.0.{index}", 50000))

    def register(browser, name):
        credentials = {"name": name, "password": password}
        account = browser.post("/api/register", json=credentials).json()["user"]
        assert account["role"] == ("admin" if name == "admin" else "user")
        return account["id"]

    with (client(241) as admin, closing(client(242)) as student,
          closing(client(243)) as other, closing(client(244)) as engineer):
        register(admin, "admin")
        register(student, "student")
        register(other, "other")
        engineer_id = register(engineer, "engineer")
        assert admin.patch(f"/api/users/{engineer_id}", json={"role": "engineer"}).status_code == 200
        credentials = {"name": "engineer", "password": password}
        assert engineer.post("/api/login", json=credentials).json()["user"]["role"] == "engineer"
        yield admin, student, other, engineer


def capture_model_calls(monkeypatch):
    """Simulate an enabled remote source selector without making network requests."""
    from fixin import models

    calls = []
    monkeypatch.setattr(models, "info", lambda: {"external": True, "available": True})
    monkeypatch.setattr(models, "respond", lambda prompt, system: calls.append(prompt) or "1")
    return calls


def test_archive_summaries_stay_supplementary_and_local(tmp_path, monkeypatch):
    with lab(tmp_path, monkeypatch) as (_, student, guest, engineer):
        guest.cookies.clear()
        clue = "violetdot neonbadge"
        target = {"instrument": "awg", "model": "AWG5000"}
        fields = {**target, "authorized": "true", "title": clue,
                  "summary": "SUMMARYONLY", "conditions": "LOCALNOTE"}
        file = ("file", ("private-name.txt", b"ARCHIVEONLY", "text/plain"))
        url = "/api/documents"
        invalid = engineer.post(url, data={**fields, "status": "published"}, files=[file])
        assert invalid.status_code == 422 and "ARCHIVEONLY" not in invalid.text
        assert engineer.get(url).json()["total"] == 0
        draft = engineer.post(url, data=fields, files=[file]).json()["document"]
        path = f"{url}/{draft['id']}"
        publish = {"action": "approve", "revision": draft["revision"], "authorized": True}
        assert engineer.post(path, json=publish).status_code == 200

        prompts = capture_model_calls(monkeypatch)
        question = {**target, "question": clue}
        public = guest.post("/api/ask", json=question).raise_for_status().json()
        assert "SUMMARYONLY" not in str(public)
        answer = student.post("/api/ask", json={**question, "allow_external": True}).json()
        assert answer["kind"] == "refer" and not prompts
        assert any(row["kind"] == "document" and row["answer"] == fields["summary"]
                   for row in answer["sources"])
        assert "ARCHIVEONLY" not in str(answer) and "private-name.txt" not in str(answer)

        # A public manual alone can reach the opted-in model. A local lead keeps the query local.
        manual = "信号触发后只输出一次就停了，为什么没有连续波形？"
        payload = {**target, "question": manual, "allow_external": True}
        assert student.post("/api/ask", json=payload).json()["kind"] == "guide"
        assert prompts
        prompts.clear()
        mixed = student.post("/api/ask", json={**payload, "question": f"{clue} {manual}"}).json()
        assert mixed["kind"] == "guide" and mixed["sources"][0]["kind"] == "manual"
        assert any(row["kind"] == "document" for row in mixed["leads"])
        assert not prompts
