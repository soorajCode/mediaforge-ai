from mediaforge.workflow.machines import JOB, MACHINES, STEP, TOPIC


def test_every_state_reachable_from_initial():
    for m in MACHINES.values():
        seen, frontier = {m.initial}, [m.initial]
        while frontier:
            for nxt in m.allowed(frontier.pop()):
                if nxt not in seen:
                    seen.add(nxt)
                    frontier.append(nxt)
        assert seen == set(m.states), m.name


def test_terminal_states():
    assert JOB.terminal == {"SUCCEEDED", "FAILED", "CANCELED"}
    assert STEP.terminal == {"done", "failed", "canceled"}
    assert TOPIC.terminal == {"produced"}


def test_job_cannot_skip_running():
    assert not JOB.can("QUEUED", "SUCCEEDED")
    assert not JOB.can("NEEDS_REVIEW", "SUCCEEDED")
    assert not JOB.can("CANCELED", "RUNNING")
