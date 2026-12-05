import io
import uuid
import httpx

BASE_URL = "http://127.0.0.1:8000"


def assert_status(resp: httpx.Response, expected: int = 200, context: str = "") -> dict:
    if resp.status_code != expected:
        raise AssertionError(
            f"[{context}] Expected HTTP {expected}, got {resp.status_code}: {resp.text}"
        )
    return resp.json()


def run_full_flow() -> None:
    sample_txt = (
        "Class 6 Mathematics - Fractions (NCERT Aligned)\n\n"
        "Adding fractions with different denominators requires finding equal parts first "
        "rather than adding numerators and denominators directly.\n\n"
        "When comparing unit fractions like 1/4 and 1/8, dividing one roti into 8 equal "
        "pieces makes each piece smaller than dividing the same roti into 4 equal pieces.\n\n"
        "A mixed fraction such as 2 1/2 means 2 whole items plus 1/2 item."
    )

    run_tag = uuid.uuid4().hex[:8]
    student_email = f"student_{run_tag}@school.edu"
    teacher_email = f"teacher_{run_tag}@school.edu"

    with httpx.Client(base_url=BASE_URL, timeout=120.0) as client:
        health = assert_status(
            client.get("/api/health/llm", params={"force": "true"}),
            200,
            "initial health check",
        )
        print("0. Router health:", health)

        # 0a. Register & login student + teacher accounts, verify no hardcoded demo students remain
        stud_reg = assert_status(
            client.post(
                "/api/auth/register",
                json={
                    "email": student_email,
                    "password": "password123",
                    "display_name": "Aarav Test",
                    "role": "student",
                    "language": "hi",
                },
            ),
            200,
            "register student",
        )
        student_id = stud_reg["user"]["id"]
        student_token = stud_reg["token"]

        teach_reg = assert_status(
            client.post(
                "/api/auth/register",
                json={
                    "email": teacher_email,
                    "password": "password123",
                    "display_name": "Meera Teacher",
                    "role": "teacher",
                    "language": "en",
                },
            ),
            200,
            "register teacher",
        )
        teacher_token = teach_reg["token"]

        login_res = assert_status(
            client.post(
                "/api/auth/login",
                json={"email": student_email, "password": "password123", "role": "student"},
            ),
            200,
            "login student",
        )
        assert login_res["user"]["id"] == student_id

        assert_status(
            client.post(
                "/api/auth/login",
                json={"email": student_email, "password": "wrong", "role": "student"},
            ),
            401,
            "reject invalid password",
        )
        assert_status(
            client.post(
                "/api/auth/login",
                json={"email": student_email, "password": "password123", "role": "teacher"},
            ),
            403,
            "reject wrong role",
        )

        me_res = assert_status(
            client.get("/api/auth/me", headers={"Authorization": f"Bearer {student_token}"}),
            200,
            "auth me",
        )
        assert me_res["user"]["email"] == student_email

        studs = assert_status(client.get("/api/students"), 200, "list students")["students"]
        stud_ids = {s["id"] for s in studs}
        assert student_id in stud_ids
        assert not ({"asha", "rahul", "kavya", "rohan"} & stud_ids), f"Hardcoded students found: {stud_ids}"

        files = {
            "file": (
                "fractions_notes.txt",
                io.BytesIO(sample_txt.encode("utf-8")),
                "text/plain",
            )
        }
        data = {"topic": "Class 6 Mathematics - Fractions"}
        upload_res = assert_status(
            client.post(
                "/teacher/upload-txt",
                files=files,
                data=data,
                headers={"Authorization": f"Bearer {teacher_token}"},
            ),
            200,
            "teacher upload txt",
        )
        assert upload_res["status"] == "uploaded"
        assert upload_res["chunks_created"] >= 1
        print("1. Uploaded TXT:", upload_res)

        pre_start = assert_status(
            client.post(
                "/api/session/start",
                json={"student_id": student_id, "phase": "pre", "language": "hi"},
            ),
            200,
            "start pre-test",
        )
        pre_session_id = pre_start["session_id"]
        first_q = pre_start["questions"][0]

        pre_ans = assert_status(
            client.post(
                "/api/answer",
                json={
                    "session_id": pre_session_id,
                    "question_id": first_q["id"],
                    "chosen_option_index": 0,
                    "hints_used": 1,
                },
            ),
            200,
            "submit pre-test answer",
        )
        assert pre_ans["diagnosis"]["correct"] is False
        assert pre_ans["diagnosis"]["misconception_id"] == "M1"
        assert "why_this_question" in pre_ans["next_item"]
        print(
            "2. Pre-test diagnosis & next item:",
            pre_ans["diagnosis"],
            "->",
            pre_ans["next_item"]["tier"],
        )

        tutor_res = assert_status(
            client.post(
                "/api/tutor/explain",
                json={
                    "student_id": student_id,
                    "question_id": first_q["id"],
                    "misconception_id": "M1",
                    "language": "hi",
                },
            ),
            200,
            "tutor explain M1 hi",
        )
        assert tutor_res["explanation"].strip()
        assert tutor_res["citation"].strip()
        assert tutor_res["visual_spec"] is not None
        assert tutor_res["visual_spec"]["template"] == "fraction_add"
        print(
            "3. Tutor explanation route:",
            tutor_res["route"],
            "| citation:",
            tutor_res["citation"],
            "| visual:",
            tutor_res["visual_spec"]["template"],
        )

        # Verify M2 and M3 visual_spec across en and kn, plus uploaded .txt syllabus visual_spec
        for misc_id, lang, expected_tpl in [
            ("M2", "en", "fraction_compare"),
            ("M3", "kn", "mixed_number"),
        ]:
            v_res = assert_status(
                client.post(
                    "/api/tutor/explain",
                    json={
                        "student_id": student_id,
                        "misconception_id": misc_id,
                        "language": lang,
                    },
                ),
                200,
                f"tutor explain {misc_id} {lang}",
            )
            assert v_res["visual_spec"] is not None
            assert v_res["visual_spec"]["template"] == expected_tpl
            assert v_res["visual_spec"]["title"][lang].strip()

        txt_tutor_res = assert_status(
            client.post(
                "/api/tutor/explain",
                json={
                    "student_id": student_id,
                    "misconception_id": "M1",
                    "language": "kn",
                    "source_filename": "fractions_notes.txt",
                },
            ),
            200,
            "tutor explain uploaded txt kn",
        )
        assert txt_tutor_res["visual_spec"] is not None
        assert txt_tutor_res["visual_spec"]["template"] in (
            "bar_breakdown",
            "process_transfer",
            "fraction_compare",
            "fraction_add",
            "mixed_number",
            "concept_compare",
            "sequence_flow",
            "concept_map",
            "answer_proof",
            "timeline_axis",
        )

        ask_res = assert_status(
            client.post(
                "/api/student/ask",
                json={
                    "student_id": student_id,
                    "syllabus_file": "fractions_notes.txt",
                    "question": "Why is 1/8 smaller than 1/4?",
                    "language": "kn",
                },
            ),
            200,
            "student ask uploaded txt kn",
        )
        assert ask_res["answer"].strip()
        assert ask_res["visual_spec"] is not None

        # Verify interactive multi-turn quiz follow-up Q&A during active session
        fu_turn1 = assert_status(
            client.post(
                "/api/tutor/followup",
                json={
                    "student_id": student_id,
                    "session_id": pre_session_id,
                    "question_id": first_q["id"],
                    "user_message": "Why is my answer wrong?",
                    "chosen_option_index": 0,
                    "misconception_id": "M1",
                    "language": "en",
                    "history": [],
                },
            ),
            200,
            "tutor followup turn 1 en",
        )
        assert fu_turn1["reply"].strip()
        assert fu_turn1["citation"].strip()
        assert len(fu_turn1["suggested_followups"]) >= 2

        fu_turn2 = assert_status(
            client.post(
                "/api/tutor/followup",
                json={
                    "student_id": student_id,
                    "session_id": pre_session_id,
                    "question_id": first_q["id"],
                    "user_message": "ಇದಕ್ಕೆ ನಿಜ ಜೀವನದ ಉದಾಹರಣೆ ತೋರಿಸಿ",
                    "chosen_option_index": 0,
                    "misconception_id": "M1",
                    "language": "kn",
                    "source_filename": "fractions_notes.txt",
                    "history": [
                        {"role": "student", "content": "Why is my answer wrong?"},
                        {"role": "tutor", "content": fu_turn1["reply"]},
                    ],
                },
            ),
            200,
            "tutor followup turn 2 kn with uploaded txt",
        )
        assert fu_turn2["reply"].strip()
        assert len(fu_turn2["suggested_followups"]) >= 2
        print("3b. Follow-up multi-turn verified (en -> kn):", fu_turn2["route"])

        post_start = assert_status(
            client.post(
                "/api/session/start",
                json={"student_id": student_id, "phase": "post", "language": "hi"},
            ),
            200,
            "start post-test",
        )
        post_session_id = post_start["session_id"]
        post_questions = post_start["questions"]

        for pq in post_questions:
            post_ans = assert_status(
                client.post(
                    "/api/answer",
                    json={
                        "session_id": post_session_id,
                        "question_id": pq["id"],
                        "chosen_option_index": 1,
                        "hints_used": 0,
                    },
                ),
                200,
                "submit post-test answer",
            )
            assert post_ans["diagnosis"]["correct"] is True

        result_res = assert_status(
            client.get(f"/api/result/{student_id}"),
            200,
            "student before/after result",
        )
        print("4. Pre/Post mastery delta:", result_res)
        assert result_res["post_score"] > result_res["pre_score"]
        assert result_res["delta"] > 0

        summary_res = assert_status(
            client.get("/api/teacher/summary"),
            200,
            "teacher summary",
        )
        pending_exps = summary_res["approval_queue"]["explanations"]
        assert len(pending_exps) >= 1
        target_exp_id = pending_exps[0]["id"]

        approve_res = assert_status(
            client.post(
                "/api/teacher/approve",
                json={
                    "target_type": "explanation",
                    "target_id": target_exp_id,
                    "action": "approved",
                    "teacher_note": "Verified Hindi roti analogy.",
                },
                headers={"Authorization": f"Bearer {teacher_token}"},
            ),
            200,
            "teacher approve explanation",
        )
        assert approve_res["status"] == "approved"
        print("5. Teacher approved explanation ID:", target_exp_id)

        audit_res = assert_status(
            client.get("/api/audit", params={"student_id": student_id}),
            200,
            "audit log check",
        )
        routes_seen = [d["route"] for d in audit_res["decisions"]]
        print(f"6. Recent routes in audit log for '{student_id}':", routes_seen)

    print("\nALL FLOW CHECKS PASSED SUCCESSFULLY.")


if __name__ == "__main__":
    run_full_flow()