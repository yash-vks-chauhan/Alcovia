// The family used to tell the story on the product page. It matches data/ as shipped, and nothing here is ever saved.

export const NOW = '2026-12-21T10:00:00+05:30';

const ALL = ['16:00', '16:30', '17:00', '17:30', '18:00', '18:30', '19:00'];

export const kabir = {
  sessions: [
    { session_id: 'S032', mentor_name: 'Sneha Pillai', start: '2026-12-25T18:00:00+05:30' },
    { session_id: 'S002', mentor_name: 'Karan Oberoi', start: '2026-12-26T16:00:00+05:30' },
  ],
  late: { title: 'Interview two professionals', due: '2026-12-20' },
  capstone: [
    { title: 'Pick a problem to solve', state: 'done', due: '2026-10-24' },
    { title: 'Build the first prototype', state: 'done', due: '2026-12-20' },
    { title: 'Test with five users', state: 'now', due: '2027-01-19' },
    { title: 'Present at Demo Day', state: 'next', due: '2027-03-11' },
  ],
  demoDay: '2027-03-11',
  notes: [
    { text: 'Reviewed progress and set tasks for next week.', from: '11 December, with Nikhil Desai' },
    { text: 'Finished user interviews and summarised findings.', from: "29 November, coach's note" },
    { text: 'Practised presenting and got feedback.', from: '26 November, with Aditya Rao' },
  ],
};

/** Where Friday's session could go. */
export const openDays = [
  { date: '2026-12-22', times: ALL },
  { date: '2026-12-23', times: ['16:00', '18:00', '18:30', '19:00'] },
  { date: '2026-12-24', times: ALL },
  { date: '2026-12-25', times: ALL },
  { date: '2026-12-26', times: ['18:30', '19:00'] },
  { date: '2026-12-27', times: ALL },
  { date: '2026-12-28', times: ALL },
  { date: '2026-12-29', times: ['16:00', '18:00', '18:30', '19:00'] },
  { date: '2027-01-04', times: ALL },
  { date: '2027-01-05', times: ALL },
  { date: '2027-01-06', times: ALL },
  { date: '2027-01-07', times: ALL },
  { date: '2027-01-08', times: ALL },
  { date: '2027-01-09', times: ALL },
  { date: '2027-01-10', times: ALL },
  { date: '2027-01-11', times: ALL },
];

export const refund = {
  question: 'What is the refund policy?',
  answer: 'A pro-rata refund is available within 14 days of the programme start date. No refunds after that.',
  updated_at: '2026-07-15',
};

/** What each person can see: parent, teen, coach. A mentor's private notes are never sent to anyone. */
export const sight = [
  ['Roadmap and progress', '3 of 8 milestones done', 'parent teen coach'],
  ['Session summaries', 'Practised presenting and got feedback', 'parent teen coach'],
  ['Staff handbook', 'Answers meant for coaches', 'coach'],
  ["Mentors' private notes", 'Never leave the mentor record', ''],
];

export const milestones = [
  'Make the first sale', 'Interview two professionals', 'Present at Demo Day', 'Publish one article', 'Pick a problem to solve',
  'Shadow a professional for a day', 'Deliver a 3-minute talk', 'Build the first prototype',
];
