import React from 'react';
import { RefreshCw, Clock } from 'lucide-react';
import StatusBadge from '../components/StatusBadge';
import DataTable, { Column } from '../components/DataTable';
import { useSyncStatus, useTriggerSync } from '../hooks/useApi';

const MOCK_HISTORY = [
  {
    id: 'sync-1',
    sync_type: 'full_sync',
    started_at: new Date(Date.now() - 3600000).toISOString(),
    packages_discovered: 5,
    status: 'completed',
  },
];

export default function SyncMonitor() {
  const { data: syncStatus, isLoading } = useSyncStatus();
  const triggerSync = useTriggerSync();

  const isRunning = syncStatus?.is_running ?? false;
  const history = (syncStatus as any)?.history?.length ? (syncStatus as any).history : MOCK_HISTORY;

  const handleTrigger = () => {
    if (window.confirm('Start a manual package synchronization now?')) {
      triggerSync.mutate();
    }
  };

  const columns: Column<any>[] = [
    { key: 'sync_type', header: 'Sync Type', sortable: true },
    {
      key: 'started_at',
      header: 'Started At',
      render: (r) => (r.started_at ? new Date(r.started_at).toLocaleString() : '—'),
    },
    { key: 'packages_discovered', header: 'Discovered', render: (r) => r.packages_discovered ?? r.new_packages ?? 0 },
    { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status || 'completed'} /> },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Synchronization Monitor</h1>
          <p className="text-sm text-gray-500 mt-1">Automated IRCTC Tourism website & PDF knowledge base sync</p>
        </div>
        <button
          onClick={handleTrigger}
          disabled={isRunning || triggerSync.isPending}
          className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 disabled:opacity-50"
        >
          <RefreshCw size={16} className={isRunning || triggerSync.isPending ? 'animate-spin' : ''} />
          {isRunning ? 'Sync In Progress...' : 'Trigger Manual Sync'}
        </button>
      </div>

      {/* Status Banner */}
      <div
        className={`rounded-xl border p-4 flex items-center justify-between ${
          isRunning ? 'bg-blue-50 border-blue-200' : 'bg-green-50 border-green-200'
        }`}
      >
        <div className="flex items-center gap-3">
          <Clock size={20} className={isRunning ? 'text-blue-600 animate-pulse' : 'text-green-600'} />
          <div>
            <div className="font-semibold text-gray-900">
              {isRunning ? 'Synchronization currently running' : 'Scheduler idle — next automatic check in ~6 hours'}
            </div>
            <div className="text-xs text-gray-600">
              Intervals: Discovery every 6h · PDF changes every 12h · Full reconciliation daily at 02:00 IST
            </div>
          </div>
        </div>
        <StatusBadge status={isRunning ? 'running' : 'idle'} variant={isRunning ? 'info' : 'success'} />
      </div>

      <DataTable columns={columns} data={history} keyExtractor={(r) => r.id} loading={isLoading} />
    </div>
  );
}
