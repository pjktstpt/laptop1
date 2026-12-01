import React from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  PieChart,
  Pie,
  Cell,
} from 'recharts';
import { MessageSquare, Users, HelpCircle } from 'lucide-react';
import StatsCard from '../components/StatsCard';

const POPULAR_PACKAGES = [
  { name: 'TEST-GOA-001', queries: 42 },
  { name: 'TEST-KASHI-001', queries: 35 },
  { name: 'TEST-KERALA-001', queries: 28 },
  { name: 'TEST-SHIMLA-001', queries: 19 },
  { name: 'TEST-RAJASTHAN-001', queries: 14 },
];

const INTENT_DIST = [
  { name: 'Pricing', value: 38 },
  { name: 'Itinerary', value: 26 },
  { name: 'Accommodation', value: 15 },
  { name: 'Transport', value: 12 },
  { name: 'Policies', value: 9 },
];

const COLORS = ['#2563eb', '#16a34a', '#9333ea', '#f59e0b', '#ef4444'];

const TOP_FAQS = [
  { question: 'What is the price of Goa Beach Paradise Tour?', count: 24, intent: 'pricing' },
  { question: 'Show day-wise itinerary for Kashi Yatra', count: 18, intent: 'itinerary' },
  { question: 'Which hotel is included in Kerala Backwaters?', count: 14, intent: 'accommodation' },
  { question: 'What are the cancellation charges?', count: 11, intent: 'booking_policies' },
];

export default function Analytics() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Chatbot Analytics</h1>
        <p className="text-sm text-gray-500 mt-1">WhatsApp conversation volume, intent breakdown, and package demand</p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatsCard title="Total Conversations" value={128} icon={Users} color="blue" />
        <StatsCard title="Total Messages" value={642} icon={MessageSquare} color="green" />
        <StatsCard title="Unanswered Rate" value="2.1%" icon={HelpCircle} color="purple" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-gray-200 p-6 shadow-sm">
          <h2 className="text-base font-semibold text-gray-900 mb-4">Most Queried Packages</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={POPULAR_PACKAGES} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis type="number" tick={{ fontSize: 12 }} />
                <YAxis dataKey="name" type="category" width={130} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="queries" fill="#2563eb" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-gray-200 p-6 shadow-sm">
          <h2 className="text-base font-semibold text-gray-900 mb-4">Intent Distribution</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={INTENT_DIST} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={85} label>
                  {INTENT_DIST.map((_, i) => (
                    <Cell key={i} fill={COLORS[i % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-gray-200 p-6 shadow-sm">
        <h2 className="text-base font-semibold text-gray-900 mb-4">Top Frequently Asked Questions</h2>
        <table className="min-w-full divide-y divide-gray-200 text-sm">
          <thead>
            <tr className="text-left text-xs font-semibold text-gray-500 uppercase">
              <th className="pb-2">Question</th>
              <th className="pb-2">Intent</th>
              <th className="pb-2">Count</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {TOP_FAQS.map((faq, idx) => (
              <tr key={idx}>
                <td className="py-2.5 text-gray-800">{faq.question}</td>
                <td className="py-2.5 font-mono text-xs text-blue-700">{faq.intent}</td>
                <td className="py-2.5 font-semibold text-gray-700">{faq.count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
