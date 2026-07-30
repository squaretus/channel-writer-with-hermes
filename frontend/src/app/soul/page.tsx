import { redirect } from "next/navigation";

/** Персона переехала во вкладку экрана агента. Роут оставлен, чтобы не ломать закладки. */
export default function SoulRedirect() {
  redirect("/agents/personal?tab=persona");
}
