'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useMutation } from '@tanstack/react-query';
import { api } from '@/lib/api';
import type { ResearchMode } from '@/lib/types';
import { useAuth } from '@/lib/auth';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { Textarea } from '@/components/ui/textarea';
import { Separator } from '@/components/ui/separator';
import { toast } from '@/hooks/use-toast';
import { Search, Brain, BookOpen, Zap, ArrowRight, CheckCircle } from 'lucide-react';

const researchModes = [
  {
    id: 'quick' as ResearchMode,
    name: 'Quick Research',
    description: 'Fast, focused research with fewer sources and concise reports',
    icon: Zap,
    color: 'border-blue-500 bg-blue-50 dark:bg-blue-900/20',
  },
  {
    id: 'standard' as ResearchMode,
    name: 'Standard Research',
    description: 'Balanced depth and breadth with web and academic sources',
    icon: BookOpen,
    color: 'border-green-500 bg-green-50 dark:bg-green-900/20',
  },
  {
    id: 'deep' as ResearchMode,
    name: 'Deep Research',
    description: 'Comprehensive analysis with contradiction detection and detailed reports',
    icon: Brain,
    color: 'border-purple-500 bg-purple-50 dark:bg-purple-900/20',
  },
];

const exampleQuestions = [
  {
    title: 'Vendor comparison',
    question: 'Compare GitHub Copilot and GitLab Duo for a 50-developer team. Use dated public pricing and documentation. Compare plan limits, data handling, and integration costs. Cite each figure, distinguish estimates from quotes, and list questions for procurement.',
  },
  {
    title: 'Engineering pilot',
    question: 'Should a software team pilot autonomous coding agents for Python bug fixes? Compare two published evaluations from the last 24 months. Cite the original studies, explain conflicting results, and propose measurable pilot criteria and stop conditions.',
  },
  {
    title: 'Market assessment',
    question: 'Assess demand for hosted developer tools among small Indian software companies over the last two years. Separate measured demand from proxies, cite the date and scope of each estimate, and identify assumptions to test in customer interviews.',
  },
  {
    title: 'Build or buy',
    question: 'Compare building a document search service with PostgreSQL and buying a hosted search service for one million public documents. State assumptions about traffic, pricing, staffing and migration. Cite public sources and identify what could change the recommendation.',
  },
];

export default function NewResearchPage() {
  const router = useRouter();
  const { user, isLoading: authLoading } = useAuth();
  const [question, setQuestion] = useState('');
  const [mode, setMode] = useState<ResearchMode>('standard');
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    const restore = () => {
      const saved = sessionStorage.getItem('research-draft');
      if (!saved) return;
      try {
        const draft = JSON.parse(saved);
        if (typeof draft.question === 'string') setQuestion(draft.question);
        if (['quick', 'standard', 'deep'].includes(draft.mode)) setMode(draft.mode);
      } catch {
        sessionStorage.removeItem('research-draft');
      }
    };
    const timer = window.setTimeout(restore, 0);
    return () => window.clearTimeout(timer);
  }, []);

  const createMutation = useMutation({
    mutationFn: async (data: { question: string; mode: ResearchMode }) => {
      return api.createResearch(data.question, data.mode);
    },
    onSuccess: (data) => {
      sessionStorage.removeItem('research-draft');
      toast({ title: 'Research started', description: 'Your research run has been created' });
      router.push(`/research/${data.id}`);
      router.refresh();
    },
    onError: (error: Error) => {
      toast({ title: 'Error', description: error.message || 'Failed to start research', variant: 'destructive' });
    },
    onSettled: () => setIsSubmitting(false),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (question.trim().length < 10 || question.length > 5000 || isSubmitting) return;
    if (!user) {
      toast({ title: 'Authentication required', description: 'Please sign in to start research', variant: 'destructive' });
      return;
    }
    setIsSubmitting(true);
    createMutation.mutate({ question: question.trim(), mode });
  };

  if (authLoading) {
    return (
      <div className="flex h-[calc(100vh-4rem)] items-center justify-center">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary" />
      </div>
    );
  }

  if (!user) {
    return (
      <div className="container mx-auto py-16 px-4 max-w-2xl">
        <Card className="text-center">
          <CardHeader>
            <CardTitle>Sign in to start research</CardTitle>
            <CardDescription>You need to be authenticated to create a new research run.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <Button asChild>
              <a href="/login">Sign In</a>
            </Button>
            <Button asChild variant="outline">
              <a href="/register">Create Account</a>
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="container mx-auto py-8 px-4 max-w-3xl">
      <div className="mb-8">
        <h1 className="text-3xl font-bold tracking-tight">New Research</h1>
        <p className="text-muted-foreground mt-1">Frame a decision, compare alternatives and check the evidence before acting.</p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-6">
        {/* Question Input */}
        <Card>
          <CardHeader>
            <CardTitle>Research Question</CardTitle>
            <CardDescription>Use public information only. External search and AI providers may receive your question and research content. Omit credentials, personal data and confidential company details.</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="space-y-4">
              <Textarea
                aria-label="Research question"
                maxLength={5000}
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="e.g., What are the current capabilities and limitations of autonomous AI coding agents?"
                rows={4}
                className="resize-none"
                disabled={isSubmitting}
              />
              <div className="text-sm text-muted-foreground">
                {question.length} / 5000 characters · Minimum 10 after trimming
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Decision briefs */}
        <Card>
          <CardHeader>
            <CardTitle>Decision briefs</CardTitle>
            <CardDescription>Choose a starting point, then edit the question above. Selecting a brief replaces your draft.</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="flex flex-wrap gap-2">
              {exampleQuestions.map((q) => (
                <Button
                  key={q.title}
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setQuestion(q.question)}
                  className="text-left h-auto py-2 px-3 min-w-0 flex-1 basis-[200px]"
                  disabled={isSubmitting}
                >
                  {q.title}
                </Button>
              ))}
            </div>
          </CardContent>
        </Card>

        {/* Research Mode */}
        <Card>
          <CardHeader>
            <CardTitle>Research Mode</CardTitle>
            <CardDescription>Choose the depth and breadth of research</CardDescription>
          </CardHeader>
          <CardContent>
            <RadioGroup value={mode} onValueChange={(v: string) => setMode(v as ResearchMode)} disabled={isSubmitting}>
              <div className="grid gap-4 md:grid-cols-3">
                {researchModes.map((m) => (
                  <label
                    key={m.id}
                    className={`relative cursor-pointer p-4 rounded-lg border-2 transition-all ${m.id === mode ? m.color : 'border-border hover:border-primary/50'}`}
                  >
                    <RadioGroupItem value={m.id} className="sr-only" />
                    <div className="flex items-start gap-3">
                      <div className="flex-shrink-0 p-2 bg-primary/10 rounded-lg">
                        <m.icon className="h-5 w-5 text-primary" />
                      </div>
                      <div>
                        <div className="font-medium">{m.name}</div>
                        <div className="text-sm text-muted-foreground mt-1">{m.description}</div>
                      </div>
                    </div>
                  </label>
                ))}
              </div>
            </RadioGroup>
          </CardContent>
        </Card>

        {/* Submit */}
        <div className="flex justify-end pt-4 border-t">
          <Button type="submit" size="lg" disabled={question.trim().length < 10 || question.length > 5000 || isSubmitting} className="w-full sm:w-auto min-w-[200px]">
            {isSubmitting ? (
              <>
                <svg className="mr-2 h-5 w-5 animate-spin" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
                Starting Research...
              </>
            ) : (
              <>
                <Search className="mr-2 h-5 w-5" />
                Start Research
                <ArrowRight className="ml-2 h-5 w-5" />
              </>
            )}
          </Button>
        </div>

        {/* How it works preview */}
        <Separator className="my-8" />
        <div className="grid gap-4 md:grid-cols-3 text-center">
          {[
            { step: 1, title: 'Plan', desc: 'Decompose into subquestions & tasks', icon: Brain },
            { step: 2, title: 'Research', desc: 'Parallel web, academic, data retrieval', icon: Search },
            { step: 3, title: 'Verify', desc: 'Validate sources, extract evidence', icon: CheckCircle },
          ].map((item) => (
            <div key={item.step} className="p-4 rounded-lg bg-muted/30">
              <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-primary/10 text-primary">
                <span className="text-xl font-bold">{item.step}</span>
              </div>
              <item.icon className="mx-auto mb-2 h-6 w-6 text-muted-foreground" />
              <h4 className="font-medium">{item.title}</h4>
              <p className="text-sm text-muted-foreground">{item.desc}</p>
            </div>
          ))}
        </div>
      </form>
    </div>
  );
}