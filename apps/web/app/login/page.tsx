'use client';

import { isAxiosError } from 'axios';
import { useState, type FormEvent } from 'react';
import Link from 'next/link';
import { useRouter, usePathname } from 'next/navigation';
import { useAuth } from '@/lib/auth';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';

export default function AccountPage() {
  const { login, register } = useAuth();
  const router = useRouter();
  const signup = usePathname() === '/register';
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const authenticate = signup ? register : login;
      await authenticate(String(data.get('email')), String(data.get('password')));
      router.replace('/research/new');
    } catch (cause) {
      if (signup && isAxiosError(cause) && cause.response?.status === 403) {
        setError("Self-registration is closed. Ask your administrator for an account.");
        return;
      }
      setError(signup ? 'Could not register. Try signing in if you already have an account.' : 'Sign-in failed. Check your email and password.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="grid min-h-screen place-items-center p-6">
      <form onSubmit={submit} className="w-full max-w-sm space-y-5 rounded-xl border p-7 shadow-sm">
        <Link href="/" className="text-sm font-medium">ResearchAgent</Link>
        <h1 className="text-2xl font-semibold">{signup ? 'Create an account' : 'Sign in'}</h1>
        <label className="block">Email<Input name="email" type="email" autoComplete="email" required /></label>
        <label className="block">Password<Input name="password" type="password" autoComplete={signup ? 'new-password' : 'current-password'} required minLength={signup ? 12 : 1} /></label>
        {error && <p role="alert">{error}</p>}
        <Button className="w-full" disabled={busy}>{busy ? 'Please wait…' : signup ? 'Create account' : 'Sign in'}</Button>
        <Link className="block text-sm underline" href={signup ? '/login' : '/register'}>{signup ? 'Sign in instead' : 'Create an account'}</Link>
      </form>
    </main>
  );
}
