import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Package, CheckCircle, AlertTriangle, MessageSquare, RefreshCw, FileCheck, ArrowRight } from 'lucide-react';
import StatsCard from '../components/StatsCard';
import StatusBadge from '../components/StatusBadge';
import { useHealth, useStats, useSyncStatus, useTriggerSync } from '../hooks/useApi';

const FALLBACK_STATS = {
  total_packages: 5,
  active_packages: 5,
  inactive_packages: 0,
  verified_documents: 4,
  total_documents: 5,
  extraction_failures: 0,
  total_conversations: 12,
  pending_syncs: 0,
  health: { backend: true, database: false, redis: true },
};

const FALLBACK_SYNCS = [
  { id: 1, sync_type: 'mock_discovery', started_at: new Date().toISOString(), status: 'completed', new_packages: 5, updated_packages: 0, failures: 0 },
];

export default function Overview() {
  const navigate = useNavigate();
  const { data: health } = useHealth();
  const { data: stats } = useStats();
  const { data: syncStatus } = useSyncStatus();
  const triggerSync = useTriggerSync();

  const displayStats = {
    total_packages: (stats as any)?.packages?.total ?? stats?.total_packages ?? FALLBACK_STATS.total_packages,
    active_packages: (stats as any)?.packages?.active ?? stats?.active_packages ?? FALLBACK_STATS.active_packages,
    verified_documents: (stats as any)?.documents?.verified ?? stats?.verified_documents ?? FALLBACK_STATS.verified_documents,
    extraction_failures: (stats as any)?.documents?.extraction_failures ?? stats?.extraction_failures ?? FALLBACK_STATS.extraction_failures,
    total_conversations: (stats as any)?.conversations?.total ?? stats?.total_conversations ?? FALLBACK_STATS.total_conversations,
    is_syncing: (stats as any)?.sync?.is_running ?? syncStatus?.is_running ?? false,
  };

  const backendUp = !!health;
  const dbUp = health?.services?.database === 'ok';
  const redisUp = health?.services?.redis === 'ok';
  const syncHistory = (syncStatus as any)?.history ?? FALLBACK_SYNCS;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">System Overview</h1>
          <p className="text-sm text-gray-500 mt-1">
            IRCTC Tourism AI WhatsApp Chatbot monitoring & knowledge base status
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={() => triggerSync.mutate()}
            disabled={triggerSync.isPending || displayStats.is_syncing}
            className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 disabled:opacity-50"
          >
            <RefreshCw size={16} className={triggerSync.isPending || displayStats.is_syncing ? 'animate-spin' : ''} />
            {displayStats.is_syncing ? 'Syncing...' : 'Trigger Sync'}
          </button>
          <button
            onClick={() => navigate('/packages')}
            className="inline-flex items-center gap-2 px-4 py-2 bg-white border border-gray-300 text-gray-700 rounded-lg text-sm font-medium hover:bg-gray-50"
          >
            View Packages <ArrowRight size={16} />
          </button>
        </div>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        <StatsCard title="Total Packages" value={displayStats.total_packages} icon={Package} color="blue" />
        <StatsCard title="Active Packages" value={displayStats.active_packages} icon={CheckCircle} color="green" />
        <StatsCard title="Verified Docs" value={displayStats.verified_documents} icon={FileCheck} color="blue" />
        <StatsCard
          title="Extraction Failures"
          value={displayStats.extraction_failures}
          icon={AlertTriangle}
          color={displayStats.extraction_failures > 0 ? 'red' : 'gray'}
        />
        <StatsCard title="Conversations" value={displayStats.total_conversations} icon={MessageSquare} color="purple" />
        <StatsCard
          title="Sync Status"
          value={displayStats.is_syncing ? 'Running' : 'Idle'}
          icon={RefreshCw}
          color={displayStats.is_syncing ? 'yellow' : 'green'}
        />
      </div>

      {/* Health + Recent Syncs */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-white rounded-xl border border-gray-200 p-6 shadow-sm">
          <h2 className="text-base font-semibold text-gray-900 mb-4">Service Health</h2>
          <div className="space-y-3">
            {[
              { name: 'FastAPI Backend', ok: backendUp, label: backendUp ? 'Healthy' : 'Offline (Mock UI)' },
              { name: 'PostgreSQL + pgvector', ok: dbUp, label: dbUp ? 'Connected' : 'Unavailable' },
              { name: 'Redis Broker', ok: redisUp, label: redisUp ? 'Connected' : 'Unavailable' },
            ].map((svc) => (
              <div key={svc.name} className="flex items-center justify-between py-2 border-b border-gray-100 last:border-0">
                <div className="flex items-center gap-2.5">
                  <span className={`w-2.5 h-2.5 rounded-full ${svc.ok ? 'bg-green-500' : 'bg-amber-500'}`} />
                  <span className="text-sm font-medium text-gray-700">{svc.name}</span>
                </div>
                <StatusBadge status={svc.label} variant={svc.ok ? 'success' : 'warning'} />
              </div>
            ))}
          </div>
        </div>

        <div className="lg:col-span-2 bg-white rounded-xl border border-gray-200 p-6 shadow-sm">
          <h2 className="text-base font-semibold text-gray-900 mb-4">Recent Synchronization Activity</h2>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-200 text-sm">
              <thead>
                <tr className="text-left text-xs font-semibold text-gray-500 uppercase">
                  <th className="pb-2">Type</th>
                  <th className="pb-2">Started</th>
                  <th className="pb-2">Discovered</th>
                  <th className="pb-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {syncHistory.slice(0, 5).map((item: any, idx: number) => (
                  <tr key={item.id ?? idx}>
                    <td className="py-2.5 font-medium text-gray-800">{item.sync_type || 'full_sync'}</td>
                    <td className="py-2.5 text-gray-500">
                      {item.started_at ? new Date(item.started_at).toLocaleString() : '—'}
                    </td>
                    <td className="py-2.5 text-gray-700">{item.packages_discovered ?? item.new_packages ?? 0}</td>
                    <td className="py-2.5">
                      <StatusBadge status={item.status || 'completed'} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
