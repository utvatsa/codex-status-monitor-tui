import { expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { snapshot } from "./test/fixtures";
import { FakeEventSource } from "./test/setup";

it("renders the plain page and picks an archived contribution", async () => {
  document.body.innerHTML = '<div id="app"></div>';
  Element.prototype.scrollIntoView = vi.fn();
  // @ts-expect-error The vendored plain entry point is JavaScript.
  await import("../public/plain/app.js");
  await waitFor(() => expect(FakeEventSource.last()).toBeTruthy());
  const data = snapshot();
  const pill = "weekly · 90 tokens · 100%";
  data.sessions[2]!.pills = [pill];
  data.usage.local = { coverage: "Local", skipped: 0, windows: [{
    label: "weekly", total: 90, resets_at: 2000000000,
    chats: [{session_id: "33333333-cccc", name: "Test contribution", detail: "in 80", pill}]
  }] };
  FakeEventSource.last().push(data);
  const user = userEvent.setup();
  await user.click(await screen.findByText(/By chat · observed/));
  await user.click(screen.getByRole("button", { name: /Test contribution/ }));
  await waitFor(() => expect(document.querySelector('[data-sid="33333333-cccc"]')).toHaveTextContent(pill));
});
