import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from bson import ObjectId
from fastapi.testclient import TestClient
from redis.exceptions import RedisError

from backend import main as backend_main
from backend.services import documents as document_service


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STRUCTURED_CONTENT = (
    PROJECT_ROOT / "tests" / "fixtures" / "structured_content.json"
)


class FakeEmbedder:
    def embed_documents(self, texts):
        return np.tile(np.asarray([[1.0, 0.0, 0.0]], dtype="float32"),
                       (len(texts), 1))

    def embed_query(self, query):
        return self.embed_documents([query])[0]


class FakeCursor:
    def __init__(self, documents, projection=None):
        self.documents = documents
        self.projection = projection or {}

    def sort(self, key, direction):
        self.documents.sort(key=lambda document: document[key], reverse=direction < 0)
        return self

    def limit(self, limit):
        self.documents = self.documents[:limit]
        return self

    async def to_list(self, length):
        documents = copy.deepcopy(self.documents[:length])
        excluded = {
            key for key, include in self.projection.items() if not include
        }
        return [
            {key: value for key, value in document.items() if key not in excluded}
            for document in documents
        ]


class FakeCollection:
    def __init__(self):
        self.documents = []
        self.indexes = []

    async def create_index(self, keys, unique=False, **kwargs):
        self.indexes.append((keys, unique))
        return "fake_index"

    async def find_one(self, query):
        for document in self.documents:
            if all(document.get(key) == value for key, value in query.items()):
                return copy.deepcopy(document)
        return None

    async def insert_one(self, document):
        saved = copy.deepcopy(document)
        saved.setdefault("_id", ObjectId())
        self.documents.append(saved)
        return SimpleNamespace(inserted_id=saved["_id"])

    async def update_one(self, query, update, upsert=False):
        for document in self.documents:
            if all(document.get(key) == value for key, value in query.items()):
                document.update(copy.deepcopy(update.get("$set", {})))
                document.update(copy.deepcopy(update.get("$setOnInsert", {})))
                return SimpleNamespace(matched_count=1, modified_count=1)
        if upsert:
            document = copy.deepcopy(query)
            document.update(copy.deepcopy(update.get("$set", {})))
            document.update(copy.deepcopy(update.get("$setOnInsert", {})))
            self.documents.append(document)
            return SimpleNamespace(matched_count=0, modified_count=0)
        return SimpleNamespace(matched_count=0, modified_count=0)

    async def delete_many(self, query):
        before = len(self.documents)
        self.documents = [
            document
            for document in self.documents
            if not all(document.get(key) == value for key, value in query.items())
        ]
        return SimpleNamespace(deleted_count=before - len(self.documents))

    async def insert_many(self, documents):
        saved = [copy.deepcopy(document) for document in documents]
        for document in saved:
            document.setdefault("_id", ObjectId())
        self.documents.extend(saved)
        return SimpleNamespace(inserted_ids=[document["_id"] for document in saved])

    def find(self, query, projection=None):
        found = [
            copy.deepcopy(document)
            for document in self.documents
            if all(document.get(key) == value for key, value in query.items())
        ]
        return FakeCursor(found, projection)


class FakeRedis:
    def __init__(self):
        self.values = {}

    def exists(self, key):
        return int(key in self.values)

    def set(self, key, value, ex):
        self.values[key] = {"value": value, "ttl": ex}
        return True


class BackendApiTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temporary_directory.name)
        self.data_dir_patch = patch.object(
            backend_main, "DATA_DIR", self.data_dir
        )
        self.data_dir_patch.start()
        self.users = FakeCollection()
        self.documents = FakeCollection()
        self.chunks = FakeCollection()
        self.questions = FakeCollection()
        self.redis = FakeRedis()
        self.collection_patches = [
            patch.object(backend_main, "users_collection", self.users),
            patch.object(backend_main, "documents_collection", self.documents),
            patch.object(backend_main, "chunks_collection", self.chunks),
            patch.object(backend_main, "questions_collection", self.questions),
            patch.object(backend_main, "redis_client", self.redis),
            patch.object(backend_main, "_indexes_ready", False),
        ]
        for collection_patch in self.collection_patches:
            collection_patch.start()
        self.user_id = ObjectId()
        self.users.documents.append(
            {
                "_id": self.user_id,
                "full_name": "Test Owner",
                "email": "owner@example.com",
                "password_hash": backend_main._hash_password("OwnerPass123!"),
                "is_active": True,
            }
        )
        self.headers = {
            "Authorization": f"Bearer {backend_main._create_access_token(str(self.user_id))}"
        }
        self.client = TestClient(backend_main.app)

    def tearDown(self):
        self.client.close()
        for collection_patch in reversed(self.collection_patches):
            collection_patch.stop()
        self.data_dir_patch.stop()
        self.temporary_directory.cleanup()

    def test_health_endpoint(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_password_hash_supports_long_passwords(self):
        password = "a" * 100
        password_hash = backend_main._hash_password(password)

        self.assertTrue(backend_main._verify_password(password, password_hash))
        self.assertFalse(backend_main._verify_password("wrong password", password_hash))

    def test_signup_and_login(self):
        signup = self.client.post(
            "/signup",
            json={
                "full_name": "New User",
                "email": "new.user@example.com",
                "password": "NewUserPass123!",
            },
        )
        login = self.client.post(
            "/login",
            json={
                "email": "new.user@example.com",
                "password": "NewUserPass123!",
            },
        )

        self.assertEqual(signup.status_code, 201)
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.json()["token_type"], "bearer")
        self.assertNotIn("password_hash", signup.json()["user"])
        stored_user = next(
            user
            for user in self.users.documents
            if user["email"] == "new.user@example.com"
        )
        self.assertTrue(stored_user["password_hash"].startswith("$argon2id$"))

    def test_logout_revokes_token_immediately(self):
        response = self.client.post("/logout", headers=self.headers)
        subsequent_request = self.client.get(
            f"/documents/{'0' * 32}", headers=self.headers
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"message": "Logged out successfully."})
        self.assertEqual(subsequent_request.status_code, 401)
        self.assertEqual(len(self.redis.values), 1)
        revoked_entry = next(iter(self.redis.values.values()))
        self.assertEqual(revoked_entry["value"], "1")
        self.assertGreater(revoked_entry["ttl"], 0)

    def test_authentication_fails_closed_when_redis_is_unavailable(self):
        class UnavailableRedis:
            def exists(self, key):
                raise RedisError("Redis unavailable")

        with patch.object(backend_main, "redis_client", UnavailableRedis()):
            response = self.client.get(
                f"/documents/{'0' * 32}", headers=self.headers
            )

        self.assertEqual(response.status_code, 503)

    def test_upload_process_and_question_endpoints(self):
        with (
            patch(
                "backend.services.documents._get_embedder",
                return_value=FakeEmbedder(),
            ),
            patch(
                "backend.services.documents.generate",
                return_value=("Answer with evidence [1].", "test"),
            ),
            STRUCTURED_CONTENT.open("rb") as structured_file,
        ):
            response = self.client.post(
                "/documents",
                headers=self.headers,
                files={
                    "file": (
                        "paper.pdf",
                        b"%PDF-1.4\nsample",
                        "application/pdf",
                    ),
                    "structured_content": (
                        "structured_content.json",
                        structured_file,
                        "application/json",
                    ),
                },
            )
            document_id = response.json()["document_id"]
            status = self.client.get(
                f"/documents/{document_id}", headers=self.headers
            )
            question = self.client.post(
                f"/documents/{document_id}/questions",
                headers=self.headers,
                json={"question": "What is attention?"},
            )
            chunks = self.client.get(
                f"/documents/{document_id}/chunks?limit=2",
                headers=self.headers,
            )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(status.status_code, 200)
        self.assertEqual(status.json()["status"], "ready")
        self.assertEqual(status.json()["chunk_count"], 89)
        self.assertEqual(question.status_code, 200)
        self.assertEqual(question.json()["answer"], "Answer with evidence [1].")
        self.assertTrue(question.json()["sources"])
        self.assertEqual(chunks.status_code, 200)
        self.assertEqual(chunks.json()["total"], 89)
        self.assertEqual(len(chunks.json()["chunks"]), 2)
        self.assertEqual(len(self.questions.documents), 1)
        self.assertEqual(
            self.questions.documents[0]["owner_id"],
            self.user_id,
        )

    def test_non_pdf_upload_is_rejected(self):
        response = self.client.post(
            "/documents",
            headers=self.headers,
            files={"file": ("notes.txt", b"not a pdf", "text/plain")},
        )

        self.assertEqual(response.status_code, 415)

    def test_question_for_unknown_document_is_not_found(self):
        response = self.client.post(
            f"/documents/{'0' * 32}/questions",
            headers=self.headers,
            json={"question": "What is attention?"},
        )

        self.assertEqual(response.status_code, 404)

    def test_document_access_requires_authentication(self):
        response = self.client.get(f"/documents/{'0' * 32}")

        self.assertEqual(response.status_code, 401)

    def test_document_is_hidden_from_other_users(self):
        document_id = "1" * 32
        self.documents.documents.append(
            {
                "_id": document_id,
                "owner_id": self.user_id,
                "filename": "private.pdf",
                "status": "ready",
            }
        )
        another_user_id = ObjectId()
        self.users.documents.append(
            {
                "_id": another_user_id,
                "full_name": "Another User",
                "email": "another@example.com",
                "is_active": True,
            }
        )
        other_headers = {
            "Authorization": (
                f"Bearer {backend_main._create_access_token(str(another_user_id))}"
            )
        }

        response = self.client.get(
            f"/documents/{document_id}",
            headers=other_headers,
        )

        self.assertEqual(response.status_code, 404)


class MinerUGeneratedAssetTests(unittest.TestCase):
    def test_command_template_uses_the_current_python_environment(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            document_dir = Path(temporary_directory)
            pdf_path = document_dir / "original.pdf"
            pdf_path.write_bytes(b"%PDF-1.4")
            output_dir = document_dir / "mineru"
            expected_json = output_dir / "structured_content.json"
            with (
                patch.object(
                    document_service,
                    "MINERU_COMMAND",
                    "{python} -m backend.pipeline.mineru_extract --input {input} "
                    "--output-dir {output_dir}",
                ),
                patch(
                    "backend.services.documents.subprocess.run"
                ) as run_process,
                patch(
                    "backend.services.documents._find_structured_content",
                    return_value=expected_json,
                ),
            ):
                run_process.return_value.returncode = 0
                structured_file = document_service._run_mineru(
                    pdf_path, document_dir
                )

        self.assertEqual(structured_file, expected_json)
        command = run_process.call_args.args[0]
        self.assertEqual(command[0], document_service.sys.executable)
        self.assertEqual(command[1:3], ["-m", "backend.pipeline.mineru_extract"])

    def test_generated_image_asset_is_kept_with_document_relative_path(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            document_dir = Path(temporary_directory)
            (document_dir / "original.pdf").write_bytes(b"%PDF-1.4")
            document_service._write_status(
                document_dir,
                {"document_id": "test-document", "status": "uploaded"},
            )
            generated_dir = document_dir / "mineru"
            image_dir = generated_dir / "images"
            image_dir.mkdir(parents=True)
            (image_dir / "figure.jpg").write_bytes(b"image-bytes")
            structured_file = generated_dir / "structured_content.json"
            structured_file.write_text(
                json.dumps(
                    {
                        "pages": [
                            {
                                "page_idx": 0,
                                "blocks": [
                                    {
                                        "type": "image",
                                        "image_source": "images/figure.jpg",
                                        "captions": [
                                            {"content": "Figure 1: Example diagram"}
                                        ],
                                    }
                                ],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            with (
                patch(
                    "backend.services.documents._run_mineru",
                    return_value=structured_file,
                ),
                patch(
                    "backend.services.documents._get_embedder",
                    return_value=FakeEmbedder(),
                ),
            ):
                document_service.process_document("test-document", document_dir)

            normalized = json.loads(
                (document_dir / "normalized_document.json").read_text(
                    encoding="utf-8"
                )
            )
            chunks = json.loads(
                (document_dir / "chunks.json").read_text(encoding="utf-8")
            )["chunks"]
            status = document_service.read_status(document_dir)
            image_exists = (generated_dir / "images" / "figure.jpg").is_file()

        self.assertEqual(status["status"], "ready")
        self.assertEqual(
            normalized["elements"][0]["asset_path"],
            "mineru/images/figure.jpg",
        )
        self.assertEqual(
            chunks[0]["metadata"]["asset_path"],
            "mineru/images/figure.jpg",
        )
        self.assertTrue(image_exists)


if __name__ == "__main__":
    unittest.main()
