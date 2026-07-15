from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ENTRYPOINT = ROOT / "hermes" / "entrypoint.sh"


def test_cron_gets_writer_only_mcp_surface():
    script = ENTRYPOINT.read_text()

    assert '"tgchan-writer"' in script
    assert '"include": WRITER_TOOLS' in script
    assert 'platform_toolsets["cron"] = ["tgchan-writer"]' in script
    assert 'platform_toolsets["telegram"] = ["tgchan", "skills", "clarify", "cronjob"]' in script
    for tool_name in (
        "get_pending",
        "get_archive",
        "recent_posts",
        "read_message",
        "web_search",
        "read_url",
        "save_draft",
    ):
        assert f'"{tool_name}"' in script


def test_managed_cron_jobs_are_updated_and_skills_attached_on_every_start():
    script = ENTRYPOINT.read_text()

    assert "CRON_SEEDED" not in script
    assert "sync_cron_job" in script
    assert 'hermes cron edit "$name"' in script
    assert '--skill "$skill"' in script
    assert 'news-post-writer' in script
    assert 'retro-post-writer' in script
