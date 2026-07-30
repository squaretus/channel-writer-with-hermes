import { redirect } from "next/navigation";

/** Навыки переехали во вкладку экрана агента. Роут оставлен, чтобы не ломать закладки. */
export default function SkillsRedirect() {
  redirect("/agents/personal?tab=skills");
}
