// Compact emoji set: "emoji keywords". The first token is the emoji.
const L = (s) => s.trim().split("\n").map((l) => { const [e, ...k] = l.trim().split(" "); return { e, k: k.join(" ") }; });

export const EMOJI = [
  { key: "smileys", icon: "😀", label: "Smileys", list: L(`
😀 grin happy smile
😃 smile happy open
😄 laugh happy joy
😁 beam grin teeth
😆 laughing squint
😅 sweat nervous laugh
🤣 rofl lol rolling
😂 tears joy lol funny
🙂 slight smile
😉 wink
😊 blush smile happy
😇 angel innocent halo
🥰 love hearts adore
😍 heart eyes love
🤩 star struck wow
😘 kiss blow
😋 yum tasty delicious
😜 wink tongue silly
🤔 thinking hmm
🤨 raised eyebrow doubt
😐 neutral
😑 expressionless
😶 silent speechless
🙄 eye roll
😏 smirk
😴 sleep tired zzz
😌 relieved calm
😎 cool sunglasses
🤓 nerd glasses
🥳 party celebrate
😢 cry sad tear
😭 sob loud cry
😤 steam angry huff
😡 angry mad rage
🤯 mind blown explode
😱 scream shocked fear
😳 flushed embarrassed
🥺 pleading puppy
😬 grimace awkward
🤗 hug
🤝 handshake deal agreement
🫡 salute respect
`) },
  { key: "gestures", icon: "👍", label: "People", list: L(`
👍 thumbs up yes ok good
👎 thumbs down no bad
👏 clap applause bravo
🙌 raised hands celebrate hooray
🙏 pray thanks please folded
💪 strong muscle flex
👌 ok perfect
✌️ peace victory
🤞 fingers crossed luck
👋 wave hello hi bye
🤙 call me shaka
👀 eyes look see
🫶 heart hands love
✍️ writing sign
🤷 shrug unsure
🙋 raise hand question
🙈 see no evil monkey
`) },
  { key: "hearts", icon: "❤️", label: "Hearts", list: L(`
❤️ red heart love
🧡 orange heart
💛 yellow heart
💚 green heart
💙 blue heart
🖤 black heart
🤍 white heart
💔 broken heart
💖 sparkling heart
💯 hundred perfect score
🔥 fire hot lit
✨ sparkles shine new
⭐ star
🌟 glowing star
💥 boom collision
🎉 party popper celebrate congratulations
🎊 confetti
🏆 trophy win
🥇 gold first medal
`) },
  { key: "work", icon: "💼", label: "Work", list: L(`
💼 briefcase work business
📌 pin pushpin
📎 paperclip attach
📝 memo note write
📄 document page contract
📅 calendar date schedule
⏰ alarm clock time deadline
⌛ hourglass waiting
✅ check done approved
❌ cross no rejected
⚠️ warning caution
💰 money bag payment
💸 money wings spend
💳 card payment
📈 chart up growth
📉 chart down
📊 bar chart stats
📣 megaphone announce campaign
🎬 clapper film video
🎥 movie camera
📷 camera photo
🎤 microphone
🎧 headphones audio
🎵 music note
💡 idea bulb
🔒 lock secure
🔑 key access
📦 package delivery
🚀 rocket launch
📱 phone mobile
💻 laptop computer
`) },
  { key: "food", icon: "🍕", label: "Food", list: L(`
🍕 pizza
🍔 burger
🌮 taco
🍜 noodles ramen
🍣 sushi
🍰 cake dessert
🍫 chocolate
🍿 popcorn
☕ coffee tea chai
🍹 cocktail drink
🥤 cup straw soda
🍋 lemon citrus
🍊 orange citrus
🍉 watermelon
🥂 cheers champagne toast
🍺 beer
🥗 salad
`) },
  { key: "travel", icon: "✈️", label: "Travel", list: L(`
✈️ plane flight travel
🚗 car drive
🚆 train
🏖️ beach holiday
🏔️ mountain
🌆 city sunset
🌧️ rain monsoon
☀️ sun sunny
🌙 moon night
🌈 rainbow
🌸 blossom flower
🌴 palm tree
🗺️ map
🏠 home house
🏢 office building
`) },
];
export const ALL_EMOJI = EMOJI.flatMap((c) => c.list);
