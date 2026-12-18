'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Textarea } from '@/components/ui/textarea';
import { Label } from '@/components/ui/label';
import { Separator } from '@/components/ui/separator';
import {
  Search,
  Brain,
  BookOpen,
  Zap,
  Shield,
  ArrowRight,
  CheckCircle,
  Github,
  Twitter,
  Linkedin,
  Mail,
} from 'lucide-react';
import { cn } from '@/lib/utils';

const features = [
  {
    icon: Brain,
    title: 'Multi-Agent Architecture',
    description: 'Nine specialized agents collaborate to plan, research, verify, and synthesize comprehensive reports.',
  },
  {
    icon: Search,
    title: 'Real Source Retrieval',
    description: 'Web search, academic papers, and data sources with full citation tracking and verification.',
  },
  {
    icon: BookOpen,
    title: 'Evidence-Grounded Reports',
    description: 'Every claim backed by verifiable evidence with clickable citations and contradiction detection.',
  },
  {
    icon: Zap,
    title: 'Live Execution Tracking',
    description: 'Watch agents work in real-time with SSE streaming, task graphs, and budget monitoring.',
  },
  {
    icon: Shield,
    title: 'Production-Ready Security',
    description: 'Prompt injection defense, SSRF protection, tenant isolation, and secure credential handling.',
  },
  {
    icon: CheckCircle,
    title: 'Quality Gates & Self-Correction',
    description: 'Automated evaluation with deterministic checks and bounded revision loops.',
  },
];

const exampleQuestions = [
  'What is the impact of autonomous AI agents on software engineering?',
  'Compare RAG and long-context LLM architectures for knowledge-intensive tasks.',
  'What are the major developments in solid-state battery research?',
  'Compare leading open-source agent orchestration frameworks.',
  'What are the economic effects of generative AI adoption?',
  'Analyze the state of quantum computing research in 2024.',
  'What are the main reliability problems in autonomous coding agents?',
];

const researchModes = [
  {
    id: 'quick',
    name: 'Quick Research',
    description: 'Fast, focused research with fewer sources and concise reports.',
    icon: Zap,
    color: 'research-blue',
  },
  {
    id: 'standard',
    name: 'Standard Research',
    description: 'Balanced depth and breadth with web and academic sources.',
    icon: BookOpen,
    color: 'research-green',
  },
  {
    id: 'deep',
    name: 'Deep Research',
    description: 'Comprehensive analysis with contradiction detection and detailed reports.',
    icon: Brain,
    color: 'research-purple',
  },
];

export default function HomePage() {
  const router = useRouter();
  const [question, setQuestion] = useState('');
  const [mode, setMode] = useState('standard');
  const [isLoading, setIsLoading] = useState(false);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    setIsLoading(true);
    sessionStorage.setItem('research-draft', JSON.stringify({ question: question.trim(), mode }));
    router.push('/research/new');
  };

  return (
    <div className="min-h-screen bg-background">
      {/* Navigation */}
      <nav className="border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60 sticky top-0 z-50">
        <div className="container mx-auto flex h-16 items-center justify-between px-4">
          <div className="flex items-center gap-2">
            <Brain className="h-8 w-8 text-primary" />
            <span className="font-bold text-xl">ResearchForge AI</span>
          </div>
          <div className="flex items-center gap-4">
            <Link href="#features" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">
              Features
            </Link>
            <Link href="#how-it-works" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">
              How It Works
            </Link>
            <Link href="/research" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">
              Dashboard
            </Link>
            <Link href="/login" className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">
              Sign in
            </Link>
          </div>
        </div>
      </nav>

      {/* Hero Section */}
      <section className="relative py-20 lg:py-32 overflow-hidden">
        <div className="container mx-auto px-4">
          <div className="max-w-4xl mx-auto text-center">
            <Badge variant="success" className="mb-6 text-sm">
              <CheckCircle className="mr-1 h-3 w-3" />
              Production-Ready Multi-Agent Research Platform
            </Badge>
            <h1 className="mb-6 text-4xl font-bold tracking-tight sm:text-5xl lg:text-6xl">
              Autonomous Research That{' '}
              <span className="text-primary">Cites Its Sources</span>
            </h1>
            <p className="mb-8 text-lg text-muted-foreground max-w-2xl mx-auto">
              ResearchForge AI deploys nine specialized agents to plan, execute, verify, and synthesize
              evidence-grounded research reports. Every claim is traceable to real sources.
            </p>

            {/* Research Input */}
            <form onSubmit={handleSubmit} className="space-y-4 max-w-3xl mx-auto">
              <div className="space-y-2">
                <Label htmlFor="question" className="text-left text-sm font-medium">
                  What would you like to research?
                </Label>
                <Textarea
                  id="question"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="e.g., What are the current capabilities and limitations of autonomous AI coding agents?"
                  rows={3}
                  className="resize-none"
                />
              </div>

              <div className="space-y-2">
                <Label className="text-left text-sm font-medium">Research Mode</Label>
                <div className="flex flex-wrap gap-2">
                  {researchModes.map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => setMode(m.id)}
                      className={cn(
                        'flex items-center gap-2 rounded-lg border px-4 py-2 text-sm font-medium transition-all',
                        mode === m.id
                          ? `border-${m.color} bg-${m.color}/10 text-${m.color}`
                          : 'border-border bg-background hover:bg-accent'
                      )}
                    >
                      <m.icon className="h-4 w-4" />
                      <span>{m.name}</span>
                    </button>
                  ))}
                </div>
              </div>

              <Button type="submit" size="xl" className="w-full" disabled={!question.trim() || isLoading}>
                <Search className="mr-2 h-5 w-5" />
                Start Research
                <ArrowRight className="ml-2 h-5 w-5" />
              </Button>
            </form>

            {/* Example Questions */}
            <div className="mt-8 space-y-3">
              <p className="text-sm text-muted-foreground">Try one of these examples:</p>
              <div className="flex flex-wrap justify-center gap-2">
                {exampleQuestions.slice(0, 4).map((q, i) => (
                  <button
                    key={i}
                    type="button"
                    onClick={() => setQuestion(q)}
                    className="text-sm text-muted-foreground hover:text-foreground transition-colors px-3 py-1 rounded border border-border bg-background"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Features Section */}
      <section id="features" className="py-20 bg-muted/30">
        <div className="container mx-auto px-4">
          <div className="max-w-2xl mx-auto text-center mb-16">
            <h2 className="mb-4 text-3xl font-bold tracking-tight">Built for Serious Research</h2>
            <p className="text-muted-foreground">
              Every component designed for production use with real integrations, not simulations.
            </p>
          </div>
          <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            {features.map((feature, i) => (
              <Card key={i} className="h-full transition-shadow hover:shadow-lg">
                <CardHeader>
                  <feature.icon className="mb-3 h-10 w-10 text-primary" aria-hidden="true" />
                  <CardTitle>{feature.title}</CardTitle>
                  <CardDescription>{feature.description}</CardDescription>
                </CardHeader>
              </Card>
            ))}
          </div>
        </div>
      </section>

      {/* How It Works Section */}
      <section id="how-it-works" className="py-20">
        <div className="container mx-auto px-4">
          <div className="max-w-2xl mx-auto text-center mb-16">
            <h2 className="mb-4 text-3xl font-bold tracking-tight">The Research Pipeline</h2>
            <p className="text-muted-foreground">
              From question to cited report — fully autonomous, fully traceable.
            </p>
          </div>
          <div className="grid gap-8 md:grid-cols-2 lg:grid-cols-4">
            {[
              { step: 1, title: 'Plan', desc: 'Decompose question into research subquestions and tasks', icon: BookOpen },
              { step: 2, title: 'Research', desc: 'Parallel web, academic, and data source retrieval', icon: Search },
              { step: 3, title: 'Verify', desc: 'Validate sources, extract evidence, check citations', icon: Shield },
              { step: 4, title: 'Synthesize', desc: 'Analyze contradictions, aggregate findings', icon: Brain },
              { step: 5, title: 'Write', desc: 'Generate structured report with citations', icon: BookOpen },
              { step: 6, title: 'Evaluate', desc: 'Quality gates, self-correction, final output', icon: CheckCircle },
            ].map((item) => (
              <div key={item.step} className="text-center">
                <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-primary/10 text-primary">
                  <span className="text-2xl font-bold">{item.step}</span>
                </div>
                <item.icon className="mx-auto mb-3 h-8 w-8 text-muted-foreground" aria-hidden="true" />
                <h3 className="mb-2 font-semibold">{item.title}</h3>
                <p className="text-sm text-muted-foreground">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA Section */}
      <section className="py-20 bg-primary text-primary-foreground">
        <div className="container mx-auto px-4 text-center">
          <h2 className="mb-4 text-3xl font-bold tracking-tight sm:text-4xl">
            Ready to Research Smarter?
          </h2>
          <p className="mb-8 text-lg text-primary-foreground/80 max-w-xl mx-auto">
            Deploy your own instance or try the live demo. Built for researchers, engineers, and analysts who need
            evidence they can trust.
          </p>
          <div className="flex flex-wrap justify-center gap-4">
            <Button size="lg" variant="secondary" className="gap-2">
              <Github className="h-5 w-5" />
              View on GitHub
            </Button>
            <Button size="lg" variant="outline" className="border-primary-foreground text-primary-foreground hover:bg-primary-foreground/10">
              <ArrowRight className="h-5 w-5" />
              Read the Docs
            </Button>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t py-12">
        <div className="container mx-auto px-4">
          <div className="grid gap-8 md:grid-cols-4">
            <div>
              <div className="flex items-center gap-2 mb-4">
                <Brain className="h-8 w-8 text-primary" />
                <span className="font-bold text-xl">ResearchForge AI</span>
              </div>
              <p className="text-sm text-muted-foreground max-w-xs">
                Autonomous multi-agent research platform producing evidence-grounded reports with full citation tracking.
              </p>
            </div>
            <div>
              <h4 className="mb-4 font-semibold">Product</h4>
              <ul className="space-y-2 text-sm text-muted-foreground">
                <li><Link href="/research" className="hover:text-foreground transition-colors">Dashboard</Link></li>
                <li><Link href="/login" className="hover:text-foreground transition-colors">Sign in</Link></li>
                <li><Link href="#" className="hover:text-foreground transition-colors">API Docs</Link></li>
                <li><Link href="#" className="hover:text-foreground transition-colors">Pricing</Link></li>
              </ul>
            </div>
            <div>
              <h4 className="mb-4 font-semibold">Resources</h4>
              <ul className="space-y-2 text-sm text-muted-foreground">
                <li><Link href="#" className="hover:text-foreground transition-colors">Documentation</Link></li>
                <li><Link href="#" className="hover:text-foreground transition-colors">Blog</Link></li>
                <li><Link href="#" className="hover:text-foreground transition-colors">Security</Link></li>
                <li><Link href="#" className="hover:text-foreground transition-colors">Status</Link></li>
              </ul>
            </div>
            <div>
              <h4 className="mb-4 font-semibold">Connect</h4>
              <div className="flex gap-4">
                <a href="https://github.com/Gaushik2008/ResearchAgent" className="text-muted-foreground hover:text-foreground transition-colors" aria-label="GitHub">
                  <Github className="h-5 w-5" />
                </a>
                <a href="#" className="text-muted-foreground hover:text-foreground transition-colors" aria-label="Twitter">
                  <Twitter className="h-5 w-5" />
                </a>
                <a href="#" className="text-muted-foreground hover:text-foreground transition-colors" aria-label="LinkedIn">
                  <Linkedin className="h-5 w-5" />
                </a>
                <a href="#" className="text-muted-foreground hover:text-foreground transition-colors" aria-label="Email">
                  <Mail className="h-5 w-5" />
                </a>
              </div>
            </div>
          </div>
          <Separator className="my-8" />
          <p className="text-center text-sm text-muted-foreground">
            © 2024 ResearchForge AI. Built for the Homingo Multi-Agent Systems Capstone.
          </p>
        </div>
      </footer>
    </div>
  );
}