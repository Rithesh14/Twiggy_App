import { useEffect, useRef, useState } from "react";
import type { AccountProfile } from "../account/api.ts";
import { type ShellKind, buildClaudeCommand } from "./chat.ts";

export function ClaudeCode({ profile }: { profile: AccountProfile }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [shell, setShell] = useState<ShellKind>("powershell");
  const [copied, setCopied] = useState(false);
  const [copyNote, setCopyNote] = useState("");
  const command = buildClaudeCommand(profile, window.location.origin, shell);

  useEffect(() => {
    const expire = () => dialog.current?.close();
    window.addEventListener("twiggy-expired", expire);
    return () => window.removeEventListener("twiggy-expired", expire);
  }, []);

  async function copy() {
    try {
      await navigator.clipboard.writeText(command);
      setCopied(true);
      setCopyNote("Command copied. Paste it in your terminal to connect Claude Code.");
    } catch {
      setCopied(false);
      setCopyNote("Select the command above and copy it manually.");
    }
  }

  return (
    <>
      <button
        type="button"
        className="link nav-claude"
        onClick={() => {
          setCopied(false);
          setCopyNote("");
          dialog.current?.showModal();
        }}
      >
        <svg
          aria-hidden="true"
          width="14"
          height="14"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.9"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <polyline points="4 17 10 11 4 5" />
          <line x1="12" y1="19" x2="20" y2="19" />
        </svg>
        <span>Claude Code</span>
      </button>
      <dialog ref={dialog} className="extras claude-modal" aria-label="Connect Claude Code">
        <div className="spread orders-modal-head">
          <h2>Connect Claude Code</h2>
          <button type="button" className="link" onClick={() => dialog.current?.close()}>
            Close
          </button>
        </div>
        <p>
          Browsers can’t launch your local terminal or edit <code>~/.claude.json</code> directly.
          Run this command to register Twiggy’s 8 MCP tools in Claude Code.
        </p>
        <fieldset className="shell-switch">
          <legend className="sr-only">Terminal type</legend>
          {(["powershell", "bash"] as const).map((kind) => (
            <button
              key={kind}
              type="button"
              className={shell === kind ? "shell-tab is-active" : "shell-tab"}
              aria-pressed={shell === kind}
              onClick={() => {
                setShell(kind);
                setCopied(false);
                setCopyNote("");
              }}
            >
              {kind === "powershell" ? "PowerShell" : "Bash / macOS / Linux"}
            </button>
          ))}
        </fieldset>
        <pre className="code-block">
          <code>{command}</code>
        </pre>
        <div className="choices claude-actions">
          <button type="button" className="solid" onClick={() => void copy()}>
            {copied ? "Copied command" : "Copy command"}
          </button>
        </div>
        {copyNote && (
          <p className="claude-status" role="status" aria-live="polite">
            {copyNote}
          </p>
        )}
        <ol className="claude-steps">
          <li>
            Paste and run in your terminal. It creates a fresh isolated token for{" "}
            <strong>{profile.city}</strong> ({profile.diet}
            {profile.allergens.length ? `, no ${profile.allergens.join(", ")}` : ""}) — no password
            or session cookie is shared.
          </li>
          <li>
            Run <code>claude</code> and type <code>/mcp</code> to verify <code>twiggy-genie</code>{" "}
            loads <strong>8 tools</strong>.
          </li>
        </ol>
        {profile.budget == null && (
          <small className="claude-note">
            Your profile has no budget cap, so this test token defaults to ₹500 (edit the number in
            the command if needed).
          </small>
        )}
      </dialog>
    </>
  );
}
