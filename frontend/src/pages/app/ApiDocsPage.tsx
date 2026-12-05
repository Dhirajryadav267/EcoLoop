import { Check, Copy, ExternalLink, KeyRound, Loader2 } from "lucide-react";
import { useState, type FormEvent } from "react";

import { FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { api, errorMessage } from "@/services/api";

interface ApiToken {
  access_token: string;
  token_type: string;
  expires_in: number;
}

function CopyButton({ text, label }: { text: string; label: string }) {
  const [done, setDone] = useState(false);
  return (
    <Button type="button" variant="outline" size="sm" aria-label={label}
      onClick={async () => {
        await navigator.clipboard?.writeText(text);
        setDone(true);
        setTimeout(() => setDone(false), 1500);
      }}>
      {done ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />} {done ? "Copied" : "Copy"}
    </Button>
  );
}

function Code({ children }: { children: string }) {
  return <pre className="max-w-full whitespace-pre-wrap break-all rounded-lg bg-forest-950 p-3 text-xs leading-relaxed text-lime-100"><code>{children}</code></pre>;
}

/** Gets an access token with email + password. No browser session is created,
 * so it never signs the admin out of the app. */
function GetToken() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [token, setToken] = useState<ApiToken | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const form = new URLSearchParams({ username: email, password });
      const { data } = await api.post<ApiToken>("/auth/token", form, {
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
      });
      setToken(data);
      setPassword("");
    } catch (err) {
      setToken(null);
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const origin = typeof window !== "undefined" ? window.location.origin : "";
  return (
    <section aria-labelledby="get-token" className="min-w-0 rounded-xl border bg-card p-4 sm:p-5">
      <h2 id="get-token" className="flex items-center gap-2 font-semibold"><KeyRound className="size-4" aria-hidden="true" /> Get a token with email and password</h2>
      <p className="mt-1 text-sm text-muted-foreground">Any EcoLoop account with a password works. The token acts as that account, so keep it private.</p>
      <form onSubmit={submit} className="mt-4 grid gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] sm:items-end">
        <div className="min-w-0 space-y-1.5">
          <Label htmlFor="token-email">Email</Label>
          <Input id="token-email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div className="min-w-0 space-y-1.5">
          <Label htmlFor="token-password">Password</Label>
          <Input id="token-password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </div>
        <Button type="submit" disabled={busy}>{busy && <Loader2 className="animate-spin" aria-hidden="true" />} Get token</Button>
      </form>
      {error && <div className="mt-3"><FormAlert>{error}</FormAlert></div>}
      {token && (
        <div className="mt-4 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-medium">Access token <span className="font-normal text-muted-foreground">· valid for {Math.round(token.expires_in / 60)} minutes</span></p>
            <CopyButton text={token.access_token} label="Copy token" />
          </div>
          <textarea readOnly aria-label="Access token" value={token.access_token} rows={3}
            className="block w-full min-w-0 resize-none break-all rounded-lg border bg-muted/40 p-2 font-mono text-xs" onFocus={(e) => e.target.select()} />
          <p className="text-xs text-muted-foreground">Use it as a header:</p>
          <Code>{`curl -H "Authorization: Bearer ${token.access_token.slice(0, 16)}…" \\\n  ${origin}/api/v1/auth/me`}</Code>
        </div>
      )}
    </section>
  );
}

function HowTo() {
  const origin = typeof window !== "undefined" ? window.location.origin : "";
  return (
    <section aria-labelledby="how-token" className="min-w-0 rounded-xl border bg-card p-4 sm:p-5">
      <h2 id="how-token" className="font-semibold">How to get an HTTP bearer token</h2>
      <ol className="mt-3 list-decimal space-y-3 break-words pl-5 text-sm">
        <li>
          <span className="font-medium">In the docs below:</span> click <span className="font-medium">Authorize</span>. Under{" "}
          <span className="font-mono text-xs">OAuth2PasswordBearer</span>, enter your email as <em>username</em> and your password, then
          Authorize. Or paste a token under <span className="font-mono text-xs">HTTPBearer</span>.
        </li>
        <li>
          <span className="font-medium">Use the form on this page</span> to get a token and copy it.
        </li>
        <li className="min-w-0">
          <span className="font-medium">From a script:</span> send your email as <span className="font-mono text-xs">username</span> plus your password as form fields:
          <div className="mt-2">
            <Code>{`curl -X POST ${origin}/api/v1/auth/token \\
  -d "username=you@example.org" \\
  --data-urlencode "password=YOUR_PASSWORD"`}</Code>
          </div>
          Then send <span className="font-mono text-xs">Authorization: Bearer &lt;access_token&gt;</span> with every request.
        </li>
      </ol>
      <p className="mt-3 text-xs text-muted-foreground">
        Tokens expire after a short time; request a new one when you get a 401. Google-only accounts have no password; set one in Account first.
      </p>
    </section>
  );
}

/** Interactive API reference (Swagger UI from the backend), shown inside the app. */
export function ApiDocsPage() {
  const [loaded, setLoaded] = useState(false);
  return (
    <div className="mx-auto min-w-0 max-w-7xl space-y-5 px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">API documentation</h1>
          <p className="mt-1 text-muted-foreground">Every endpoint, with request and response shapes. "Try it out" calls the live API.</p>
        </div>
        <Button asChild variant="outline" size="sm">
          <a href="/api/docs" target="_blank" rel="noopener noreferrer"><ExternalLink aria-hidden="true" /> Open full screen</a>
        </Button>
      </div>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <HowTo />
        <GetToken />
      </div>
      <div className="relative overflow-hidden rounded-xl border bg-white">
        {!loaded && (
          <p className="absolute inset-0 flex items-center justify-center gap-2 text-sm text-muted-foreground" role="status">
            <Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading documentation…
          </p>
        )}
        <iframe src="/api/docs" title="EcoLoop API documentation" onLoad={() => setLoaded(true)} className="block h-[calc(100dvh-8rem)] min-h-[32rem] w-full" />
      </div>
    </div>
  );
}
