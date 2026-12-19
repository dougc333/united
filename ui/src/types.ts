export interface TemporalQueue {
  queue: string;
  workflow_pollers: string[];
  activity_pollers: string[];
  backlog: number;
}

export interface TemporalWorkflow {
  id: string;
  type: string;
  status: string;
  queue: string;
  start: string;
}
