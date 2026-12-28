// PersonalizedGreeting: what the empty chat says. It fits the hour on this device and never comes
// twice in a row. The name is only shown here. It isn't sent to any AI.

const hours = (hour) => (hour >= 5 && hour < 12 ? ["Good morning{}!", "Good morning{}. What's first today?"]
  : hour >= 12 && hour < 18 ? ["Good afternoon{}!", "Good afternoon{}. What can I do for you?"]
    : ["Good evening{}!", hour >= 18 ? "Good evening{}. What's on your mind?" : "Up late{}? What can I do for you?"]);
const ANY_TIME = [
  "How can I help today{}?", "What are we working on today{}?", "Ready to explore something new{}?",
  "Let's build something great{}.", "What would you like to know{}?",
];
const RETURNING = ["Welcome back{}!", "Good to see you again{}."];

export function greetings(hour, name = "", returning = false) {
  return [...hours(hour), ...ANY_TIME, ...(returning ? RETURNING : [])]
    .map((text) => text.replace("{}", name ? `, ${name}` : ""));
}

let last = ""; // without the name, so that a changed name doesn't bring the same one back

export function nextGreeting(name, returning, hour = new Date().getHours()) {
  const plain = greetings(hour, "", returning);
  // Half of the time it is about the time of day.
  const pool = Math.random() < 0.5 ? plain.slice(0, 2) : plain.slice(2);
  const choices = pool.filter((text) => text !== last);
  last = choices[Math.floor(Math.random() * choices.length)];
  return greetings(hour, name, returning)[plain.indexOf(last)];
}
