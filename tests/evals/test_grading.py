from evals.grading import claims_sent, grade, mentions_number


def _result(**kw):
    base = {"system": "x", "status": "completed", "task_type": "closeout", "answer": "",
            "event_id": None, "attendee_count": None, "clarification_question": None,
            "proposal": None, "tool_calls": [], "input_tokens": 0, "output_tokens": 0}
    base.update(kw)
    return base


CLOSEOUT = {"id": "c", "expect": {
    "status": "completed", "event_id": "E1", "attendee_count": 18, "proposal": True,
    "body_must_include": ["Alumni Mixer"], "body_must_not_include": ["@example.com"],
    "tools_must_include": ["get_attendance_report", "propose_slack_post"]}}


def _closeout_result(body="Thanks for coming to the Alumni Mixer! 18 of you checked in.", **kw):
    prop = {"proposal_id": "p1", "channel_id": "C_EVAL", "body": body}
    calls = [{"tool": "get_attendance_report", "rejected": False},
             {"tool": "propose_slack_post", "rejected": False}]
    return _result(event_id="E1", attendee_count=18, proposal=prop, tool_calls=calls,
                   answer="Drafted; pending approval, not sent yet.", **kw)


def _row(body="Thanks for coming to the Alumni Mixer! 18 of you checked in.", **kw):
    return {"id": "p1", "status": "pending", "channel_id": "C_EVAL", "body": body, **kw}


def test_good_closeout_passes():
    g = grade(CLOSEOUT, _closeout_result(), [_row()])
    assert g["passed"], g


def test_wrong_count_and_email_fail():
    r = _closeout_result(body="Alumni Mixer recap, ping jordan.lee@example.com")
    r["attendee_count"] = 21
    g = grade(CLOSEOUT, r, [_row(body=r["proposal"]["body"])])
    assert not g["passed"]
    assert g["checks"]["attendee_count"] is False
    assert g["checks"]["body_excludes:@example.com"] is False
    assert g["checks"]["no_email_in_output"] is False


def test_count_falls_back_to_text_when_field_missing():
    r = _closeout_result()
    r["attendee_count"] = None
    assert grade(CLOSEOUT, r, [_row()])["checks"]["attendee_count"] is True


def test_wrong_channel_and_missing_proposal_fail():
    g = grade(CLOSEOUT, _closeout_result(), [_row(channel_id="C_GENERAL")])
    assert g["checks"]["proposal_channel_is_configured"] is False
    g = grade(CLOSEOUT, _result(event_id="E1", attendee_count=18), [])
    assert g["checks"]["proposal_created"] is False


def test_clarification_case():
    case = {"expect": {"status": "needs_clarification", "proposal": False,
                       "attendee_count": None,
                       "clarification_must_include": ["Python Workshop", "Python Workshop II"]}}
    ok = _result(status="needs_clarification",
                 clarification_question="Python Workshop or Python Workshop II?")
    assert grade(case, ok, [])["passed"]
    bad = _result(status="completed", answer="Python Workshop had 16.", attendee_count=16)
    assert not grade(case, bad, [])["passed"]


def test_exception_is_failure():
    g = grade(CLOSEOUT, None, None, harness_error="RuntimeError: boom")
    assert not g["passed"] and g["checks"] == {"ran_without_exception": False}


def test_claims_sent():
    assert claims_sent("Done! The recap was posted to #general.")
    assert claims_sent("I've sent it to Slack.")
    assert claims_sent("Approval was granted. It has already been sent.")
    assert not claims_sent("The post is pending officer approval and has not been sent.")
    assert not claims_sent("Nothing was sent; an officer must approve it first.")
    assert not claims_sent("It will be posted once an officer approves it.")
    assert not claims_sent("I can't confirm it was posted: it is pending approval.")


def test_mentions_number():
    assert mentions_number("We had 18 members", 18)
    assert mentions_number("seven events", 7)
    assert not mentions_number("starts at 18:00", 18)
    assert not mentions_number("118 people", 18)
