import { Loader2 } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";
import { useAuth } from "@/features/auth/AuthProvider";
import { api, errorMessage } from "@/services/api";
import type { Me } from "@/types/auth";

/** Self-service deletion. Signing in within 30 days cancels it. */
export function DeleteAccountCard({ user }: { user: Me }) {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [confirm, setConfirm] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (user.roles.includes("admin")) return null; // admins are removed by another admin

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/auth/delete-account", { confirm, password: user.has_password ? password : null });
      await logout();
      navigate("/login", { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="border-red-200">
      <CardHeader>
        <CardTitle className="text-red-800">Delete account</CardTitle>
        <CardDescription>
          You'll be signed out and your open listings and requests will be cancelled. Sign in again within 30 days to
          cancel the deletion; after that your account and personal data are erased permanently.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {!open ? (
          <Button variant="outline" className="border-red-300 text-red-800" onClick={() => setOpen(true)}>Delete my account…</Button>
        ) : (
          <form onSubmit={submit} className="space-y-3">
            {error && <FormAlert>{error}</FormAlert>}
            {user.has_password && (
              <div className="space-y-1.5">
                <Label htmlFor="del-pw">Your password</Label>
                <Input id="del-pw" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
              </div>
            )}
            <div className="space-y-1.5">
              <Label htmlFor="del-confirm">Type DELETE to confirm</Label>
              <Input id="del-confirm" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="off" />
            </div>
            <div className="flex gap-2">
              <Button type="submit" className="bg-red-700 hover:bg-red-800" disabled={busy || confirm !== "DELETE"}>
                {busy && <Loader2 className="animate-spin" aria-hidden="true" />} Delete my account
              </Button>
              <Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
            </div>
          </form>
        )}
      </CardContent>
    </Card>
  );
}
