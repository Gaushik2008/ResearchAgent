import type { Metadata, Viewport } from 'next';
import './globals.css';
import { Providers } from '@/components/providers';

export const metadata: Metadata = {
  title: {
    default: 'ResearchForge AI | Autonomous Multi-Agent Research Platform',
    template: '%s | ResearchForge AI',
  },
  description: 'An autonomous multi-agent AI research platform that produces evidence-grounded research reports with full citation tracking.',
  keywords: ['AI research', 'multi-agent', 'autonomous research', 'evidence-based', 'academic research'],
  authors: [{ name: 'ResearchForge AI' }],
  creator: 'ResearchForge AI',
  publisher: 'ResearchForge AI',
  robots: 'index, follow',
  openGraph: {
    type: 'website',
    locale: 'en_US',
    siteName: 'ResearchForge AI',
    title: 'ResearchForge AI | Autonomous Multi-Agent Research Platform',
    description: 'An autonomous multi-agent AI research platform that produces evidence-grounded research reports with full citation tracking.',
    images: [
      {
        url: '/og-image.png',
        width: 1200,
        height: 630,
        alt: 'ResearchForge AI',
      },
    ],
  },
  twitter: {
    card: 'summary_large_image',
    title: 'ResearchForge AI',
    description: 'An autonomous multi-agent AI research platform that produces evidence-grounded research reports.',
    images: ['/og-image.png'],
  },
};

export const viewport: Viewport = {
  themeColor: [
    { media: '(prefers-color-scheme: light)', color: 'white' },
    { media: '(prefers-color-scheme: dark)', color: '#0a0a0a' },
  ],
  width: 'device-width',
  initialScale: 1,
  maximumScale: 5,
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="font-sans antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}