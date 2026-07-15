from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ENTRYPOINT = ROOT / "hermes" / "entrypoint.sh"


def test_tool_search_defaults_to_auto_and_cron_uses_autopublisher_surface():
    script = ENTRYPOINT.read_text()

    assert 'os.environ.get("TOOL_SEARCH_MODE", "auto")' in script
    assert 'platform_toolsets["cron"] = ["tgchan-autopublisher"]' in script
    assert 'platform_toolsets["telegram"] = ["tgchan", "skills", "clarify", "cronjob"]' in script
    assert '"publish_researched_post"' in script
    autopublish_block = script.split("AUTOPUBLISH_TOOLS =", 1)[1].split("]", 1)[0]
    assert '"approve_draft"' not in autopublish_block
    assert '"save_draft"' not in autopublish_block
    for tool_name in (
        "get_pending",
        "get_archive",
        "recent_posts",
        "read_message",
        "web_search",
        "read_url",
    ):
        assert f'"{tool_name}"' in script


def test_managed_cron_jobs_are_updated_and_skills_attached_on_every_start():
    script = ENTRYPOINT.read_text()

    assert "CRON_SEEDED" not in script
    assert "sync_cron_job" in script
    assert 'hermes cron edit "$name"' in script
    assert '--skill "$skill"' in script
    assert '--deliver local' in script
    assert '--deliver telegram' not in script
    assert 'news-autopublisher' in script
    assert 'retro-post-writer' in script
