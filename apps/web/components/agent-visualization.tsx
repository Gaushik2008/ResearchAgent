'use client';

import type { AgentStatus, TaskRecord } from '@/lib/types';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Progress } from '@/components/ui/progress';
import { ScrollArea } from '@/components/ui/scroll-area';
import {
  Brain,
  Search,
  FileText,
  Zap,
  Shield,
  Network,
  AlertCircle,
  GitBranch,
  Loader2,
  CheckCircle,
  XCircle,
  Clock,
  ChevronRight,
} from 'lucide-react';

interface AgentConfig {
  label: string;
  icon: React.ComponentType<React.SVGProps<SVGSVGElement>>;
  color: string;
  bgColor: string;
  description: string;
}

const agentConfig: Record<string, AgentConfig> = {
  planner: { label: 'Planner', icon: Brain, color: 'text-purple-500', bgColor: 'bg-purple-100 dark:bg-purple-900/30', description: 'Creates research plans' },
  web_researcher: { label: 'Web Researcher', icon: Search, color: 'text-blue-500', bgColor: 'bg-blue-100 dark:bg-blue-900/30', description: 'Web search & retrieval' },
  academic_researcher: { label: 'Academic Researcher', icon: FileText, color: 'text-green-500', bgColor: 'bg-green-100 dark:bg-green-900/30', description: 'Academic papers & literature' },
  data_researcher: { label: 'Data Researcher', icon: Zap, color: 'text-orange-500', bgColor: 'bg-orange-100 dark:bg-orange-900/30', description: 'Statistics & numerical data' },
  source_verifier: { label: 'Source Verifier', icon: Shield, color: 'text-teal-500', bgColor: 'bg-teal-100 dark:bg-teal-900/30', description: 'Validates source credibility' },
  evidence_analyst: { label: 'Evidence Analyst', icon: Network, color: 'text-indigo-500', bgColor: 'bg-indigo-100 dark:bg-indigo-900/30', description: 'Extracts & maps evidence' },
  report_writer: { label: 'Report Writer', icon: FileText, color: 'text-pink-500', bgColor: 'bg-pink-100 dark:bg-pink-900/30', description: 'Generates final report' },
  critic: { label: 'Critic', icon: AlertCircle, color: 'text-red-500', bgColor: 'bg-red-100 dark:bg-red-900/30', description: 'Evaluates report quality' },
  supervisor: { label: 'Supervisor', icon: GitBranch, color: 'text-gray-500', bgColor: 'bg-gray-100 dark:bg-gray-800', description: 'Orchestrates workflow' },
};

const agentOrder = [
  'planner',
  'web_researcher',
  'academic_researcher',
  'data_researcher',
  'source_verifier',
  'evidence_analyst',
  'report_writer',
  'critic',
  'supervisor',
];

const stageConfig = {
  planning: ['planner'],
  researching: ['web_researcher', 'academic_researcher', 'data_researcher'],
  verifying: ['source_verifier'],
  synthesizing: ['evidence_analyst'],
  writing: ['report_writer'],
  evaluating: ['critic'],
  revising: ['report_writer', 'critic'],
};

const statusConfig = {
  idle: { label: 'Idle', color: 'text-gray-500', bgColor: 'bg-gray-100 dark:bg-gray-800', icon: Clock },
  running: { label: 'Running', color: 'text-blue-500', bgColor: 'bg-blue-100 dark:bg-blue-900/30', icon: Loader2 },
  completed: { label: 'Completed', color: 'text-green-500', bgColor: 'bg-green-100 dark:bg-green-900/30', icon: CheckCircle },
  failed: { label: 'Failed', color: 'text-red-500', bgColor: 'bg-red-100 dark:bg-red-900/30', icon: XCircle },
};

interface AgentVisualizationProps {
  agents: AgentStatus[];
  tasks: TaskRecord[];
  currentStage: string;
  className?: string;
  showDetails?: boolean;
}

export function AgentVisualization({
  agents,
  tasks,
  currentStage,
  className = '',
  showDetails = true,
}: AgentVisualizationProps) {
  const agentMap = new Map(agents.map((a) => [a.agent_type, a]));

  const getAgentStatus = (agentType: string) => {
    const agent = agentMap.get(agentType);
    return agent?.status || 'idle';
  };

  const getAgentTasks = (agentType: string) => {
    return tasks.filter((t) => t.agent_type === agentType);
  };

  const getCompletedCount = (agentType: string) => {
    const agentTasks = getAgentTasks(agentType);
    return agentTasks.filter((t) => t.status === 'completed').length;
  };

  const getTotalCount = (agentType: string) => {
    return getAgentTasks(agentType).length;
  };

  const currentStageAgents = stageConfig[currentStage as keyof typeof stageConfig] || [];

  return (
    <div className={`space-y-4 ${className}`}>
      {/* Current Stage Indicator */}
      <Card>
        <CardContent className="pt-4 pb-2">
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-2">
              <span className="text-sm text-muted-foreground">Current Stage:</span>
              <Badge variant="default" className="text-capitalize">
                {currentStage}
              </Badge>
            </div>
            <div className="flex items-center gap-1 text-sm text-muted-foreground">
              Active agents:
              {currentStageAgents.map((a, i) => {
                const Icon = agentConfig[a].icon;
                return (
                  <span key={a} className="flex items-center gap-1">
                    <Icon className={`${agentConfig[a].color} h-3 w-3`} />
                    {agentConfig[a].label}
                    {i < currentStageAgents.length - 1 && <ChevronRight className="h-3 w-3 text-muted-foreground/50" />}
                  </span>
                );
              })}
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Agent Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {agentOrder.map((agentType) => {
          const config = agentConfig[agentType];
          const agentStatus = getAgentStatus(agentType);
          const status = statusConfig[agentStatus as keyof typeof statusConfig] || statusConfig.idle;
          const isActive = currentStageAgents.includes(agentType);
          const completed = getCompletedCount(agentType);
          const total = getTotalCount(agentType);

          const Icon = config.icon;

          return (
            <Card
              key={agentType}
              className={`relative transition-all ${isActive ? 'ring-2 ring-primary/50 border-primary/20' : ''}`}
            >
              <CardHeader className="pb-2">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <div className={`p-2 rounded-lg ${config.bgColor}`}>
                      <Icon className={`${config.color} h-5 w-5`} />
                    </div>
                    <div>
                      <CardTitle className="text-base font-medium">{config.label}</CardTitle>
                      <p className="text-xs text-muted-foreground">{config.description}</p>
                    </div>
                  </div>
                  <Badge variant="secondary" className={status.bgColor}>
                    {status.icon && <status.icon className={`h-3 w-3 ${status.color}`} />}
                    <span className={status.color}>{status.label}</span>
                  </Badge>
                </div>
              </CardHeader>

              {showDetails && (
                <CardContent className="pt-0 space-y-3">
                  <div className="flex items-center justify-between text-sm">
                    <span className="text-muted-foreground">Tasks</span>
                    <span className="font-medium">{completed} / {total}</span>
                  </div>
                  {total > 0 && (
                    <Progress value={(completed / total) * 100} className="h-1.5" />
                  )}

                  {total > 0 && (
                    <div className="space-y-1 max-h-32 overflow-y-auto">
                      {getAgentTasks(agentType).slice(0, 5).map((task) => (
                        <div key={task.task_id} className="flex items-center gap-2 text-xs">
                          <span className={`h-1.5 w-1.5 rounded-full ${
                            task.status === 'completed' ? 'bg-green-500' :
                            task.status === 'in_progress' ? 'bg-blue-500 animate-pulse' :
                            task.status === 'failed' ? 'bg-red-500' :
                            'bg-gray-400'
                          }`} />
                          <span className="truncate flex-1">{task.name}</span>
                          <Badge variant="secondary" className={
                            task.status === 'completed' ? 'bg-green-100 text-green-700 text-[10px]' :
                            task.status === 'in_progress' ? 'bg-blue-100 text-blue-700 text-[10px]' :
                            task.status === 'failed' ? 'bg-red-100 text-red-700 text-[10px]' :
                            'bg-gray-100 text-gray-700 text-[10px]'
                          }>
                            {task.status}
                          </Badge>
                        </div>
                      ))}
                      {getAgentTasks(agentType).length > 5 && (
                        <p className="text-xs text-muted-foreground text-center">
                          +{getAgentTasks(agentType).length - 5} more tasks
                        </p>
                      )}
                    </div>
                  )}

                  {agentStatus === 'running' && (
                    <div className="flex items-center gap-2 text-xs text-blue-500">
                      <Loader2 className="h-3 w-3 animate-spin" />
                      <span>Processing...</span>
                    </div>
                  )}
                </CardContent>
              )}
            </Card>
          );
        })}
      </div>

      {/* Workflow Flow */}
      {showDetails && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg flex items-center gap-2">
              <GitBranch className="h-4 w-4" />
              Workflow Flow
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ScrollArea className="h-[200px]">
              <div className="flex items-center gap-2 overflow-x-auto pb-4">
                {[
                  { id: 'planning', label: 'Planning', agents: ['planner'] },
                  { id: 'researching', label: 'Researching', agents: ['web_researcher', 'academic_researcher', 'data_researcher'] },
                  { id: 'verifying', label: 'Verifying', agents: ['source_verifier'] },
                  { id: 'synthesizing', label: 'Synthesizing', agents: ['evidence_analyst'] },
                  { id: 'writing', label: 'Writing', agents: ['report_writer'] },
                  { id: 'evaluating', label: 'Evaluating', agents: ['critic'] },
                ].map((stage, i) => (
                  <div key={stage.id} className={`flex flex-col items-center gap-2 min-w-[140px] ${stage.id === currentStage ? 'text-primary' : 'text-muted-foreground'}`}>
                    <div className="flex items-center gap-1">
                      {stage.agents.map((a, j) => {
                        const Icon = agentConfig[a].icon;
                        return (
                          <div key={`${stage.id}-${j}`} className={`w-8 h-8 rounded-lg flex items-center justify-center ${agentConfig[a].bgColor} ${stage.id === currentStage ? 'ring-2 ring-primary' : ''}`}>
                            <Icon className={`${agentConfig[a].color} h-4 w-4`} />
                          </div>
                        );
                      })}
                    </div>
                    <span className="text-xs font-medium capitalize whitespace-nowrap">{stage.label}</span>
                    {i < 5 && <ChevronRight className="h-4 w-4 text-muted-foreground/50" />}
                  </div>
                ))}
              </div>
            </ScrollArea>
          </CardContent>
        </Card>
      )}

      {/* Handoff Visualization */}
      {showDetails && tasks.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg flex items-center gap-2">
              <Network className="h-4 w-4" />
              Task Dependencies
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2 max-h-60 overflow-y-auto">
              {tasks
                .filter((t) => t.dependencies.length > 0)
                .slice(0, 10)
                .map((task) => (
                  <div key={task.task_id} className="flex items-center gap-2 p-2 bg-muted/50 rounded">
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium truncate">{task.name}</p>
                      <p className="text-xs text-muted-foreground capitalize">{task.agent_type.replace('_', ' ')}</p>
                    </div>
                    <div className="flex items-center gap-1 text-xs text-muted-foreground">
                      <span>Depends on:</span>
                      {task.dependencies.slice(0, 3).map((dep, i) => (
                        <span key={dep} className="bg-primary/10 text-primary px-1.5 py-0.5 rounded text-[10px]">
                          {dep.slice(0, 12)}...
                        </span>
                      ))}
                      {task.dependencies.length > 3 && <span className="text-xs text-muted-foreground">+{task.dependencies.length - 3} more</span>}
                    </div>
                  </div>
                ))}
              {tasks.filter((t) => t.dependencies.length > 0).length === 0 && (
                <p className="text-muted-foreground text-center py-4">No task dependencies</p>
              )}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

export default AgentVisualization;