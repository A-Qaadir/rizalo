import { redirect } from "next/navigation";

export default function Root() {
  // There is no session wiring yet. Phase 4 adds the backend; until then,
  // the root sends the user to the login screen.
  redirect("/login");
}
