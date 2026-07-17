from __future__ import annotations

from app.mcp.registry import tool


@tool(category="Публикация")
async def generate_editorial_image(
    run_id: str, prompt: str, aspect_ratio: str = "16:9"
) -> dict:
    """Создай максимум одну доверенную иллюстрацию на editorial slot.

    Возвращённый image_ref можно передать только в publish_researched_post того же run_id.
    Проси conceptual/editorial illustration, а не поддельное документальное фото события;
    не добавляй в prompt утверждения, которых нет в исследованных источниках.
    """
    from app.services.editorial_images import ImageReceiptError, generate_for_run

    try:
        return await generate_for_run(
            run_id=run_id, prompt=prompt, aspect_ratio=aspect_ratio
        )
    except ImageReceiptError as exc:
        return {
            "ok": False,
            "status": "blocked",
            "outcome": "image_generation_unavailable",
            "error": str(exc),
        }
