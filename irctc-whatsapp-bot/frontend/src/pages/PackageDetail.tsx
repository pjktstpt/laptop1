import React, { useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, ExternalLink, RefreshCw } from 'lucide-react';
import StatusBadge from '../components/StatusBadge';
import { usePackage, useReprocessPackage } from '../hooks/useApi';

type TabKey = 'overview' | 'pricing' | 'itinerary' | 'accommodation' | 'transport' | 'documents';

export default function PackageDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [tab, setTab] = useState<TabKey>('overview');
  const numericId = id && /^\d+$/.test(id) ? Number(id) : null;
  const { data: pkg } = usePackage(numericId);
  const reprocess = useReprocessPackage();

  const displayPkg = pkg || {
    id: 1,
    package_code: id || 'TEST-GOA-001',
    name: `SYNTHETIC TEST DATA - ${id || 'Goa Beach Paradise Tour'}`,
    category: 'domestic',
    destination: 'Goa',
    duration_days: 6,
    duration_nights: 5,
    status: 'active' as const,
    source_url: `https://www.irctctourism.com/package/${id || 'TEST-GOA-001'}`,
    description: 'Synthetic test package detail shown when backend database is offline.',
    last_synced_at: new Date().toISOString(),
    prices: [
      { id: 1, package_id: 1, price_type: 'double_occ', amount: 15000, currency: 'INR', is_validated: true },
      { id: 2, package_id: 1, price_type: 'single_occ', amount: 18000, currency: 'INR', is_validated: true },
      { id: 3, package_id: 1, price_type: 'child', amount: 10000, currency: 'INR', is_validated: true },
    ],
    itinerary: [
      { id: 1, package_id: 1, day_number: 1, title: 'Arrival & Check-in', description: 'Arrival and hotel check-in.' },
      { id: 2, package_id: 1, day_number: 2, title: 'Local Sightseeing', description: 'Full-day sightseeing tour.' },
    ],
    accommodations: [
      { id: 1, package_id: 1, city: 'Goa', hotel_name: 'Test Resort (3-Star)', category: '3-Star', nights: 5 },
    ],
    transports: [
      { id: 1, package_id: 1, transport_type: 'train' as const, from_location: 'Mumbai', to_location: 'Madgaon', train_number: '12051', class: '2AC' },
    ],
    documents: [],
  };

  const tabs: { key: TabKey; label: string }[] = [
    { key: 'overview', label: 'Overview' },
    { key: 'pricing', label: 'Pricing' },
    { key: 'itinerary', label: 'Itinerary' },
    { key: 'accommodation', label: 'Accommodation' },
    { key: 'transport', label: 'Transport' },
    { key: 'documents', label: 'Documents' },
  ];

  return (
    <div className="space-y-6">
      <button
        onClick={() => navigate('/packages')}
        className="inline-flex items-center gap-1.5 text-sm text-gray-600 hover:text-gray-900"
      >
        <ArrowLeft size={16} /> Back to Packages
      </button>

      <div className="bg-white rounded-xl border border-gray-200 p-6 shadow-sm">
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div>
            <div className="flex items-center gap-3">
              <span className="font-mono text-xs bg-blue-50 text-blue-700 px-2.5 py-1 rounded font-semibold">
                {displayPkg.package_code}
              </span>
              <StatusBadge status={displayPkg.status} />
            </div>
            <h1 className="text-2xl font-bold text-gray-900 mt-2">{displayPkg.name}</h1>
            <p className="text-sm text-gray-500 mt-1">
              {displayPkg.destination} · {displayPkg.category} · Last synced:{' '}
              {displayPkg.last_synced_at ? new Date(displayPkg.last_synced_at).toLocaleString() : '—'}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <a
              href={displayPkg.source_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-700 hover:bg-gray-50"
            >
              Official Source <ExternalLink size={14} />
            </a>
            {numericId && (
              <button
                onClick={() => reprocess.mutate(numericId)}
                disabled={reprocess.isPending}
                className="inline-flex items-center gap-1.5 px-3 py-2 bg-blue-600 text-white rounded-lg text-sm hover:bg-blue-700 disabled:opacity-50"
              >
                <RefreshCw size={14} className={reprocess.isPending ? 'animate-spin' : ''} /> Reprocess
              </button>
            )}
          </div>
        </div>

        {/* Tabs */}
        <div className="flex gap-2 border-b border-gray-200 mt-6 overflow-x-auto">
          {tabs.map((t) => (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={`px-4 py-2.5 text-sm font-medium border-b-2 whitespace-nowrap ${
                tab === t.key
                  ? 'border-blue-600 text-blue-600'
                  : 'border-transparent text-gray-500 hover:text-gray-700'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="pt-6">
          {tab === 'overview' && (
            <div className="space-y-4 text-sm text-gray-700">
              <p>{displayPkg.description || 'No description available.'}</p>
            </div>
          )}

          {tab === 'pricing' && (
            <table className="min-w-full divide-y divide-gray-200 text-sm">
              <thead>
                <tr className="text-left text-xs font-semibold text-gray-500 uppercase">
                  <th className="py-2">Type</th>
                  <th className="py-2">Amount</th>
                  <th className="py-2">Currency</th>
                  <th className="py-2">Validated</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {(displayPkg.prices || []).map((p: any) => (
                  <tr key={p.id}>
                    <td className="py-2.5 font-medium">{p.price_type}</td>
                    <td className="py-2.5">₹{Number(p.amount).toLocaleString('en-IN')}</td>
                    <td className="py-2.5">{p.currency}</td>
                    <td className="py-2.5">
                      <StatusBadge status={p.is_validated ? 'verified' : 'pending'} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {tab === 'itinerary' && (
            <div className="space-y-3">
              {(displayPkg.itinerary || []).map((day: any) => (
                <div key={day.id} className="p-4 rounded-lg bg-gray-50 border border-gray-200">
                  <div className="font-semibold text-gray-900">
                    Day {day.day_number}: {day.title || day.destination}
                  </div>
                  <p className="text-sm text-gray-600 mt-1">{day.description}</p>
                </div>
              ))}
            </div>
          )}

          {tab === 'accommodation' && (
            <div className="space-y-3">
              {(displayPkg.accommodations || []).map((acc: any) => (
                <div key={acc.id} className="p-4 rounded-lg bg-gray-50 border border-gray-200 flex justify-between">
                  <div>
                    <div className="font-semibold text-gray-900">{acc.hotel_name}</div>
                    <div className="text-sm text-gray-500">{acc.city} · {acc.category}</div>
                  </div>
                  <div className="text-sm font-medium text-gray-700">{acc.nights} nights</div>
                </div>
              ))}
            </div>
          )}

          {tab === 'transport' && (
            <div className="space-y-3">
              {(displayPkg.transports || []).map((tr: any) => (
                <div key={tr.id} className="p-4 rounded-lg bg-gray-50 border border-gray-200 text-sm">
                  <span className="font-semibold uppercase">{tr.transport_type}</span> · {tr.from_location} →{' '}
                  {tr.to_location} {tr.train_number ? `(Train #${tr.train_number})` : ''} {tr.class || ''}
                </div>
              ))}
            </div>
          )}

          {tab === 'documents' && (
            <div className="text-sm text-gray-500">
              {(displayPkg.documents || []).length === 0
                ? 'No PDF documents attached to this package yet.'
                : `${displayPkg.documents?.length} document(s) attached.`}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
