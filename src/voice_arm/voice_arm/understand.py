"""Turns a sentence in English, Hindi or a mix into commands for the robot.

    "laal cube uthao phir beech mein rakho"  ->  [pick red_cube, place middle]

1. Stop words are found with a plain rule, before anything else.
2. The sentence is split at words like "then" and "phir".
3. A small text classifier says what kind of command each part is (intent.py).
4. The details (colour, direction, distance ...) are read with word lists (words.py).
5. The command is only accepted if the sentence contains what it needs. A pick needs a colour, for
   example. If anything is missing, `Unclear` is raised and nothing moves. It never guesses.
6. It never does half a sentence either: if a number, size, thing or direction was said and the plan
   doesn't use it, it asks.
"""
from dataclasses import dataclass, replace
import math

from .abilities import check, checked, to_command
from . import names
from .commands import (Command, DEFAULT_ANGLE, DEFAULT_DISTANCE, DIRECTIONS, JOINTS, SKILL_NAMES,
                       Unclear)
from .intent import counts, intent_model
from .words import FILLER, fold, read_number, split_words, Word

MOST_STEPS = 6
AGAIN_PLEASE = 'I did not understand that. Please say it again.'
TOO_WIDE = 'The yellow box is too wide for my hand, but I can push it.'
DABBA = {fold(w) for w in 'dabba dabbe dibba dibbe डिब्बा डिब्बे डब्बा डब्बे'.split()}
LITTLE = {'cm': 0.02, 'degree': math.radians(5)}
UNITS = {'cm': 0.01, 'mm': 0.001, 'm': 1.0}
JOINT_SIGNS = {joint: signs for joint, signs in JOINTS.values()}
JOINT_NAMES = {'joint_1': 'base', 'joint_2': 'shoulder', 'joint_3': 'elbow', 'joint_4': 'forearm',
               'joint_5': 'wrist', 'joint_6': 'hand'}
THEN = {fold(w) for w in 'then afterwards फिर phir fir तब tab'.split()}
AGAIN = {fold(w) for w in 'से se'.split()}                 # "phir se" means again, not then
AFTER = {fold(w) for w in 'उसके इसके uske iske'.split()}, {fold(w) for w in 'बाद baad'.split()}
AND = {fold(w) for w in 'and और aur'.split()} | {','}
GO = {fold(w) for w in 'move हिलो हिलना हिल hilo hilna hil चलो chalo चलना chalna मूव'.split()}
NOT = {fold(w) for w in "मत mat dont don't नहीं nahi not".split()}
DO = {fold(w) for w in 'do karo कर करो kar'.split()}
BUT = {fold(w) for w in 'but only just lekin magar par pe se लेकिन मगर पर से mein में with a the way manner'.split()}
TIMES = {'once': 1, 'twice': 2, 'thrice': 3}
SHAPES = 'circle', 'square', 'triangle', 'star', 'eight'
BOX = fold('box')
SAY = {fold(w) for w in 'say kahun kahu kahoon bolun bolu boloon कहूँ कहूं बोलूँ बोलूं tell'.split()}
WHEN = {fold(w) for w in 'when if whenever jab agar जब अगर'.split()}
DOING = {'pakdo': 'pakadkar pakadke pakdkar पकड़कर पकड़के', 'uthao': 'uthakar uthake uthaake उठाकर उठाके', 'lo': 'lekar leke लेकर लेके', 'rakho': 'rakhkar rakhke रखकर रखके', 'kholo': 'kholkar kholke खोलकर'}
AFTER_DOING = {fold(w): do for do, forms in DOING.items() for w in forms.split()}     # "uthakar": after picking up
EXACTLY = {fold(w) for w in 'on in onto atop'.split()}          # "right on top", "right in front"
START = {fold(w) for w in 'start starting started rest resting beginning शुरू शुरुआती आराम'.split()}
ASKING = {fold(w) for w in 'is are was were does did has who whose why how what where which when'.split()}
CAN = {fold(w) for w in 'sakte sakti sakta सकते सकती सकता'.split()}
NO_NUMBERS = {fold(w) for w in 'for too to'.split()}
VERY, IS = ({fold(w) for w in words.split()} for words in (
    'so very bahut itna itni itne बहुत इतना इतनी इतने', 'are is ho hai hain kyun rahe raha why है हो हैं क्यों रहे रहा'))
# A name of a new command doesn't end before these: "when I say clean up ..."
GO_ON = {fold(w) for w in 'up down off out on in it me of over and time'.split()}
LIKING = [[fold('i'), fold(w)] for w in ('like', 'love', 'hate', 'see', 'saw', 'had', 'have')]
MEANS = {fold(w) for w in 'means mean matlab मतलब'.split()}


@dataclass
class Understood:
    commands: list
    hindi: bool             # answer in this language


def understand(sentence):
    """Sentence -> Understood. Raises Unclear with the spoken answer if it is not clear."""
    words = split_words(sentence)
    hindi = is_hindi(words)
    try:
        return Understood([c if c.action in ('stop', 'remember') else checked(c) for c in read_commands(words)], hindi)
    except Unclear as reason:
        reason.hindi = hindi
        raise


def parse(sentence):
    return understand(sentence).commands


def is_hindi(words):
    return any(w.hindi for w in words)


def says_stop(words):
    """The direct rule for stopping. Better one stop too many than one too few."""
    texts = [w.text for w in words]
    if any(w.get('flag') == 'stop' for w in words):
        return True
    if [w.get('flag') for w in words if w.text not in DO][:1] == ['enough'] and len(words) <= 2:
        return True
    first = [t for t in texts if t not in FILLER][:3]
    if first[:1] in ([fold('wait')], [fold('stay')]) or first[:2] == ['hold', 'on'] and first[2:] != ['to']:      # "wait", "hold on"
        return True
    # "don't move", "hilo mat", "mat hilo", "do not move"
    for i, text in enumerate(texts):
        if text in GO and (set(texts[max(0, i - 1):i]) | set(texts[i + 1:i + 2])) & NOT:
            return True
    return False


def read_commands(words):
    if says_stop(words):
        return [Command('stop')]
    words = names.mark(words)
    new = new_command(words)
    if new:
        return [new]
    words = [Word('thoda', (('flag', 'little'),), True) if w.text == 'jara' and words[i + 1:] and words[i + 1].text in ('sa', 'aur') else w
             for i, w in enumerate(words)]                      # "zara" alone only means please
    words = [w for w in words if w.text not in FILLER]
    if [w.text for w in words[:2]] == ['go', fold('ahead')] and len(words) > 3 and not words[2].get('number') and not words[2].get('direction'):
        words = words[2 + (words[2].text == 'and'):]            # "go ahead and wave" has nothing to do with forward
    words = can_you(words)
    if 'if' in [w.text for w in words[1:]] and words[-1].text == fold('mind'):        # "..., if you don't mind"
        words = words[:[w.text for w in words].index('if', 1)]
    words = [w for i, w in enumerate(words) if not (w.text == 'right' and words[i + 1:] and     # "right beside" is no direction
                                                    (words[i + 1].get('flag') in ('near', 'behind') or words[i + 1].text in EXACTLY))]
    if not any(w.text != ',' for w in words):
        raise Unclear('I did not hear a command.')
    parts = split_steps(words)
    commands = [c for part in parts for c in read_step(part)]
    commands = tidied(commands)
    if len(commands) > MOST_STEPS:
        raise Unclear(f'That is too much at once. I can do {MOST_STEPS} steps.')
    # A lesson is a dialogue, so its commands can't be chained.
    if len(commands) > 1 and any(c.action in ('learn', 'save', 'forget') for c in commands):
        raise Unclear('Please say learning commands one at a time.')
    return commands


def tidied(commands):
    """Two steps that are really one: "take red and put it behind blue" is the same as "put red behind blue"."""
    for i, (first, second) in reversed(list(enumerate(zip(commands, commands[1:])))):
        if first == second and first.action == 'swap':          # "red where blue is, and blue where red is"
            del commands[i]
            continue
        if first.action == 'pick' and second.action == 'put_at' and '_cube ' not in second.target:     # "take red and put it behind blue"
            commands[i:i + 2] = [replace(second, target=f'{first.target} {second.target}')]
        elif first.action == 'pick' and second.action == 'stack' and ' ' not in second.target and first.target != second.target:
            commands[i:i + 2] = [replace(second, target=f'{first.target} {second.target}')]
    return commands


def can_you(words):
    """"Kya tum tower bana sakte ho" is a polite way to ask for a tower. "Kya kar sakte ho" is a question."""
    texts = [w.text for w in words]
    if texts[:1] != [fold('kya')] or not CAN & set(texts) or texts[1:2] == ['kar']:
        return words
    rest = [w for w in words[1:] if w.text not in CAN | {'tum', 'ap', 'ho', 'hai', 'hain'}]
    return rest if any(w.get('colour') or w.get('flag') or w.get('direction') for w in rest) else words


def fold_name(text):
    """The name of a command that was taught, in the simple spelling."""
    return ' '.join(w.text for w in split_words(text) if w.text not in FILLER and w.text != ',')


def new_command(words):
    """"When I say tea time, pick up the red cube" -> Command('remember', 'tea time', (pick,)), or None."""
    texts = [w.text for w in words]
    said = next((i for i, t in enumerate(texts) if t in SAY and set(texts[max(0, i - 4):i]) & WHEN), None)
    means = next((i for i, t in enumerate(texts) if t in MEANS and i), None)
    if said is not None:
        rest = words[said + 1:]
        ends = [i for i, w in enumerate(rest) if w.text in (',', 'to', 'then') and 0 < i <= 4 and rest[i - 1].text not in AND][:1] or range(1, min(5, len(rest)))
    elif means is not None and means <= 5:
        rest, ends = [w for w in words[:means] if w.text not in ('ka', 'let')] + words[means:], [means - texts[:means].count('ka')]
    else:
        return None
    best, reason = None, Unclear('When you say that, what shall I do? For example, when I say tea time, go home.')
    for end in ends:
        steps = [w for w in rest[end:]]
        if steps and steps[0].text != ',' and (steps[0].text in GO_ON or intent_model().unknown(steps[:1])):
            continue
        while steps and steps[0].text in (',', 'to', 'then', 'hai', *MEANS):
            steps.pop(0)
        name = ' '.join(w.text for w in rest[:end] if w.text not in FILLER)
        try:
            commands = read_commands(steps)
        except Unclear as error:
            reason = error
            continue
        sure = intent_model().sureness([w for w in split_steps([w for w in steps if w.text not in FILLER])[0]])
        if name and commands[0].action not in ('stop', 'remember') and (best is None or sure > best[0]):
            best = sure, Command('remember', name, tuple(map(checked, commands)))
            if sure > 0.45:
                break                           # the shortest name that leaves a clear command
    if best is None:
        raise reason
    return best[1]


def split_steps(words):
    """Cut at "then" words. At "and" only if both sides are complete commands."""
    parts, part, i = [], [], 0
    joined = []
    for word in words:                              # "rakh ke" is one word: "rakhke"
        if word.text == 'ke' and joined and joined[-1].text in ('rakh', 'utha', fold('pakad')):
            joined[-1] = split_words(joined[-1].text + 'ke')[0]
        else:
            joined.append(word)
    words = joined
    while i < len(words):
        text = words[i].text
        following = words[i + 1].text if i + 1 < len(words) else ''
        if text in THEN and not following and part and part[-1].get('flag') == 'times':        # "ek baar phir"
            part = [*part[:-2], Word('again', (('flag', 'again'),), words[i].hindi)]
        elif text in THEN and following not in AGAIN:
            parts.append(part)
            part = []
        elif text in AFTER[0] and following in AFTER[1]:
            parts.append(part)
            part, i = [], i + 1
        elif text == 'after' and following == 'that':
            parts.append(part)
            part, i = [], i + 1
        else:
            part.append(words[i])
        i += 1
    parts.append(part)
    parts = [strip_and(p) for p in parts]
    while len(parts) > 1 and not parts[0]:          # "then go home"
        parts.pop(0)
    if not all(parts):
        raise Unclear('I only heard half of that.')
    return [step for p in parts for step in split_and(p)]


def strip_and(words):
    while words and words[0].text in AND and len(words) > 1:
        words = words[1:]
    while words and words[-1].text in AND:
        words = words[:-1]
    return words


def split_and(words):
    texts = [w.text for w in words]
    at_once = {('one', 'go'), ('same', 'time')} & set(zip(texts, texts[1:]))
    if at_once or any(w.get('flag') == 'together' and not counts(words, i) for i, w in enumerate(words)):
        return [[w for w in words if w.text != ',']]        # "up and left at the same time" is one movement
    for i, word in enumerate(words):
        doing = word.text in AFTER_DOING and 0 < i < len(words) - 1     # "uthakar ghar jao": pick up, then go home
        if word.text in AND and words[i - 1].get('number') is None or doing:
            left, right = strip_and(words[:i]), strip_and(words[i + doing:])
            if doing:
                left = [*left, *split_words(AFTER_DOING[word.text])]
            try:
                first = read_step(left)
            except Unclear:
                continue
            if right and only_names(right):
                raise Unclear('One thing at a time, please.')   # "pick up the red cube and the blue cube"
            try:
                if first[0].action == 'move_by' and right and all(w.get('direction') for w in right):
                    right = [Word('go', (('flag', 'go'),)), *right]         # "move right and down"
                if first[0].action == 'set_speed' and read_step(strip_and(right)) == first:
                    continue                                    # "speed aur badhao" is one step
                if doing and read_step(right)[0].action in ('place', 'stack', 'put_at', 'push'):
                    continue                                    # these take the cube themselves
                right = split_and(right)
                for step in right:
                    read_step(step)
                return [left, *right]
            except Unclear:
                continue
    return [[w for w in words if w.text != ',']]


def only_names(words):
    """True for "the blue cube": a thing, but nothing to do with it."""
    return any(w.get('colour') or w.get('flag') in ('cube', 'wall', 'obstacle') for w in words) and \
        all(w.get('colour') or w.get('flag') in ('cube', 'wall', 'obstacle', 'wala', 'all') or w.text == 'the' for w in words)


# --- one step ------------------------------------------------------------------------------------

class Details:
    """Everything the word lists find in one step."""

    def __init__(self, words):
        self.words = words
        self.flags = {w.get('flag') for i, w in enumerate(words) if not (w.get('number') and counts(words, i))} - {None}
        self.colours = [(i, w.get('colour')) for i, w in enumerate(words) if w.get('colour')]
        self.other_colour = next((w.get('other_colour') for w in words if w.get('other_colour')), None)
        self.directions = {w.get('direction') for w in words} - {None}
        self.middle = any(w.get('place') and not {'from', 'of'} & {v.text for v in words[max(0, i - 2):i]}
                          for i, w in enumerate(words))
        self.skills = [w.get('skill') for w in words if w.get('skill')]
        self.joint = self._joint()
        self.unit, self.amount, self.bad_amount = self._amount()

    def _joint(self):
        for i, w in enumerate(self.words):
            if w.get('joint'):
                return w.get('joint')
            if w.get('flag') == 'joint':
                near = self.words[i + 1:i + 2]
                number = near[0].text if near and near[0].text.isdigit() else near and near[0].get('number')
                return f'joint_{number}' if number and str(number) in '123456' else 'unknown'
        return None

    def _amount(self):
        """(unit, value, True if the number makes no sense)"""
        units = [(i, w.get('unit')) for i, w in enumerate(self.words) if w.get('unit')]
        if not units:
            # A number without unit, except the one of "joint two" and "do" (also "give" in Hindi).
            loose = [w for i, w in enumerate(self.words) if w.get('number') and w.text not in ('do', 'ek', 'one', *NO_NUMBERS)
                     and (i == 0 or self.words[i - 1].get('flag') != 'joint')]
            loose = [w for w in loose if not (w.get('flag') == 'together' and self.words[self.words.index(w) - 1].text == 'ke')]
            loose += [w for i, w in enumerate(self.words) if w.text.replace('.', '').isdigit()
                      and (i == 0 or self.words[i - 1].get('flag') != 'joint')]
            return None, None, bool(loose)
        if len(units) > 1:
            return units[0][1], None, True
        i, unit = units[0]
        value, used = read_number(self.words[:i])
        before = self.words[i - used - 1] if used and i - used - 1 >= 0 else Word('')
        doubled = before.get('number') is not None and before.text != 'do'
        if before.get('number') and i - used - 2 >= 0 and self.words[i - used - 2].get('flag') == 'joint':
            doubled = False                 # "joint two twenty degrees"
        return unit, value, not value or doubled


def read_step(words):
    """The commands for one step. Usually one, two for "put the red cube on the left"."""
    if any(w.get('flag') == 'negation' for w in words) and not {w.get('flag') for w in words} & {'slow', 'fast', 'bigger', 'smaller'}:
        raise Unclear('Okay, I will not do that.')
    words, times = how_often(words)
    try:
        commands = read_plain(words)
        commands = at_another_pace(words) or commands       # "wave slowly" is about one time only
    except Unclear:
        commands = at_another_pace(words)
        if not commands:
            raise
    if times > 1:
        commands[-1] = replace(commands[-1], times=times)
    return commands


def how_often(words):
    """Take "three times", "teen baar" or "twice" out of the sentence: (the other words, how often)."""
    for i, word in enumerate(words):
        if word.get('flag') in TIMES:
            return words[:i] + words[i + 1:], TIMES[word.get('flag')]
        if word.get('flag') == 'times' and i:
            end = i - (words[i - 1].text in ('more', 'aur'))          # "three more times"
            number, used = read_number(words[:end])
            if number and number >= 2 and number == int(number):    # a word stays, so that "three more times" means again
                more = [Word('again', (('flag', 'again'),))] if words[i - 1].text in ('more', 'aur') else []
                return words[:end - used] + more + words[i + 1:], int(number)
        if word.get('flag') in SHAPES and not (word.get('number') and counts(words, i)) and i:        # "two circles"
            number, used = read_number(words[:i])
            if words[i - 1].text == 'do' and not any(w.hindi for w in words):        # "do circle" is English
                continue
            if number and number >= 2 and number == int(number) and words[i - 1].text not in NO_NUMBERS:
                return words[:i - used] + words[i:], int(number)
    return words, 1


def at_another_pace(words):
    """ "wave slowly", "phir se karo lekin tez": the commands with a pace for this one time, or None."""
    paces = {w.get('flag') for w in words} & {'slow', 'fast'}
    if len(paces) != 1:
        return None
    if any((a.get('flag'), b.text) in (('slow', fold('down')), ('fast', fold('up'))) for a, b in zip(words, words[1:])):     # "slow down a little"
        return None
    rest = list(words)
    for i in reversed([i for i, w in enumerate(words) if w.get('flag') in paces]):
        del rest[i]
        while i < len(rest) and rest[i].text in BUT and rest[i].get('flag') is None:
            del rest[i]
        while i and rest[i - 1].text in BUT | {'thoda', 'aur', 'more', 'bit', 'litle', 'time'}:
            i -= 1
            del rest[i]
    try:
        commands = read_plain(rest)
    except Unclear:
        return None
    if commands[0].action == 'set_speed' or commands[0].action == 'repeat' and not says_again(rest):
        return None
    return [replace(c, pace={'slow': 'slower', 'fast': 'faster'}[next(iter(paces))]) for c in commands]


def says_again(words):
    return any(w.get('flag') == 'again' or w.text in THEN or w.text in ('same', 'vahi', 'aur', 'more') for w in words)


def is_question(words):
    texts = [w.text for w in words]
    polite = texts[:2] in (['how', 'about'], ['what', 'about'], ['why', 'not']) or texts[1:2] and words[1].get('flag') == 'negation'
    return texts[0] in ASKING and not polite


def read_plain(words):
    d = Details(words)
    intent, sure = intent_model().classify(words)
    if names_box(d) and not d.colours and 'out_of_way' in d.flags and not intent_model().unknown(words):
        intent, sure = 'push', True
    if [w.text for w in words[:2]] in LIKING and [w.text for w in words[2:3]] != ['to']:     # "I like the blue block" asks for nothing
        raise Unclear(AGAIN_PLEASE)
    if names.is_lesson(words):
        intent, sure = 'learn', True
    if intent == 'none' or not sure:
        raise Unclear(why_unclear(d))
    commands = BUILD[intent](d)
    # "Is the red cube on the left?" wants an answer, not a movement. "At the blue cube" is only half a sentence.
    need(not is_question(words) or commands[0].action in ('answer', 'help', 'point_at', 'set_speed'), AGAIN_PLEASE)
    need(words[0].text != 'at' or commands[0].action != 'pick', AGAIN_PLEASE)
    nothing_forgotten(d, commands)
    return commands


# Directions that belong to the verb and mean no way: "pick up", "put down", "go back home", "slow down".
VERB_WAYS = {'pick': {'up'}, 'place': {'down', 'back'}, 'stack': {'up', 'down', 'back'}, 'put_at': {'up', 'down', 'back', 'forward'},
             'go_to_pose': {'back', 'up', 'down'}, 'set_speed': {'up', 'down'}, 'tower': {'up', 'down'}, 'line_up': {'up', 'down'},
             'wall': {'up', 'down', 'forward'}, 'repeat': {'back'}, 'gripper': {'up', 'down'}, 'wave': {'up'}, 'draw': {'up'},
             'help': {'up'}, 'answer': {'left', 'right', 'up', 'down', 'forward', 'back'}, 'push': {'forward', 'back'}, 'swap': {'back'}}
# Words that ask for a certain action. If the plan has another one, something was missed.
THINGS_TO_DO = {'home': {'go_to_pose'}, 'line': {'line_up'}, 'tower': {'tower'}, 'swap': {'swap'}, 'star': {'draw'}, 'triangle': {'draw'},
                'open': {'gripper', 'place', 'push'}, 'close': {'gripper', 'put_at', 'set_speed', 'answer', 'move_by', 'push'}}
WITH_NUMBER = 'move_by', 'move_joint', 'put_at', 'push', 'draw'


def nothing_forgotten(d, commands):
    """Ask if something was said that the plan doesn't contain."""
    told = ' '.join(f'{c.action} {c.target} {" ".join(map(str, c.values))}' for c in commands)
    actions = {c.action for c in commands}
    left = [colour for _, colour in d.colours if colour not in told and told.strip() != 'answer holding']
    spare = set().union(*(VERB_WAYS.get(a, set()) for a in actions))
    if not actions & {'move_by', 'move_joint'}:
        left += [way for way in sorted(d.directions - spare) if way not in told]
    left += [name for name, done in THINGS_TO_DO.items() if name in d.flags and not actions & done and name not in told]
    if d.middle and 'middle' not in told and not told.endswith('wall ') and not actions & {'push', 'answer'} and told.strip() != 'wall remove':
        left.append('middle')
    if {'all'} & d.flags and 'cube' in d.flags and actions & {'pick', 'place', 'stack', 'put_at'}:
        left.append('all')
    if any(w.text == fold('between') for w in d.words):
        left.append('between')
    if 'wall' in d.flags and 'wall' not in told and told.strip() != 'answer table':
        left.append('wall')
    if 'obstacle' in d.flags and 'obstacle' not in told and not d.colours:
        left.append('box')
    if d.flags & {'bigger', 'smaller'} and not actions & {'draw', 'refine', 'set_speed', 'push'}:
        left.append('bigger' if 'bigger' in d.flags else 'smaller')
    if (d.unit or d.bad_amount) and not actions & set(WITH_NUMBER):
        numbers = [w.text for w in d.words if w.get('number') and w.text not in (*NO_NUMBERS, 'one', 'ek') or w.text.replace('.', '').isdigit()]
        if not (actions & {'tower', 'line_up', 'answer'} and not d.unit and numbers in ([fold('three')], ['tin'], ['3'])):
            left.append(' '.join(numbers) or d.unit)
    if left:
        raise Unclear(f'What about "{left[0]}"? Please say it again in other words.')


def said_all(sentence, commands):
    """The same question for a whole sentence and a plan from the language model. Raises Unclear."""
    nothing_forgotten(Details(how_often([w for w in split_words(sentence) if w.text not in FILLER])[0]), commands)


def from_steps(sentence, steps):
    """The plan of the language model -> commands, after the same checks as every other plan. Raises Unclear. [] means: no command."""
    try:
        commands = tidied([to_command(check(step)) for step in steps or []])
    except (KeyError, TypeError, ValueError):
        raise Unclear(AGAIN_PLEASE) from None
    if commands:
        said_all(sentence, commands)
    return commands


def why_unclear(d):
    if d.other_colour and ('cube' in d.flags or 'wala' in d.flags):
        return f'I do not have a {d.other_colour} cube. I can take red, green or blue.'
    if d.directions and not d.joint and len(d.words) <= 2:
        return 'Move where? For example, move left ten centimetres.'
    return AGAIN_PLEASE


def need(condition, answer):
    if not condition:
        raise Unclear(answer)


def names_box(d):
    """The tall yellow box, which is too wide for the hand."""
    return 'obstacle' in d.flags or d.other_colour == 'yellow' and any(w.text in (BOX, *DABBA) for w in d.words)


def thing_named(d, answer):
    """A cube, the wall or the box."""
    if d.colours:
        return cube_named(d)
    need(names_box(d) or not d.other_colour, f'I do not have a {d.other_colour} cube. I can take red, green or blue.')
    if 'wall' in d.flags:
        return 'wall'
    need(names_box(d) or any(w.text == BOX for w in d.words), answer)
    return 'obstacle'


def cube_named(d):
    need(not names_box(d) or d.colours, TOO_WIDE)
    if d.other_colour:
        raise Unclear(f'I do not have a {d.other_colour} cube. I can take red, green or blue.')
    need(d.colours, 'Which cube? Red, green or blue?')
    need(len({c for _, c in d.colours}) == 1, 'One cube at a time, please. Red, green or blue?')
    need(d.flags & {'cube', 'wala'} or not intent_model().unknown(d.words),
         'I can only pick up the red, green or blue cube.')
    return d.colours[0][1] + '_cube'


def pick(d):
    if relation(d):
        return put_at(d)
    cube = Command('pick', cube_named(d))
    # "laal cube uthakar left mein rakho", "move the red cube to the left"
    return [cube, place_only(d)] if d.flags & {'put', 'go'} and place_name(d) else [cube]


def place_name(d):
    sides = d.directions & {'left', 'right'}
    names = sorted(sides) + ['middle'] * d.middle
    need(len(names) <= 1, 'Put it where? Left, right or middle?')
    return names[0] if names else ''


def place_only(d):
    name = place_name(d)
    need(name or not d.directions & {'forward', 'back'} or any(w.text in ('table', 'tebal', 'mej') for w in d.words),
         'I can put it on the left, on the right or in the middle.')
    need(name or 'up' not in d.directions, 'On top of which cube? Red, green or blue?')
    return Command('place', name)


def place(d):
    if relation(d):
        return put_at(d)
    if names_box(d) and not d.colours:
        need(d.directions & {'left', 'right'}, TOO_WIDE)
        return push(d)
    if d.colours:
        if len({c for _, c in d.colours}) == 2 or on_marker(d):
            return stack(d)
        cube = cube_named(d)
        need(place_name(d) or 'down' in d.directions, 'Put it where? Left, right or middle?')
        return [Command('pick', cube), place_only(d)] if place_name(d) else [Command('place')]
    need(not d.other_colour, 'I can take the red, green or blue cube.')
    need(d.flags & {'put', 'cube', 'it', 'gripper'} or 'down' in d.directions or not intent_model().unknown(d.words),
         AGAIN_PLEASE)
    need(not intent_model().unknown(d.words) or place_name(d) and d.flags & {'it', 'cube'},
         'Put it where? Left, right or middle?')
    return [place_only(d)]


def on_marker(d):
    """Colour of the cube that something is put on, or None.

    English: "on (top of) the red cube". Hindi: "laal cube par" or "laal cube ke upar"."""
    for i, colour in d.colours:
        after = i + 1
        while after < len(d.words) and (d.words[after].get('flag') in ('cube', 'wala')
                                        or d.words[after].text in ('ke', 'ki')):
            after += 1
        if after < len(d.words) and (d.words[after].get('flag') == 'on_hindi'
                                     or d.words[after].hindi and d.words[after].get('direction') == 'up'):
            return colour
    for i, colour in d.colours:
        before = i - 1
        while before >= 0 and d.words[before].text in ('top', 'of', 'the', 'ov'):
            before -= 1
        if before >= 0 and d.words[before].get('flag') == 'on_english':
            return colour
    return None


def stack(d):
    colours = {c for _, c in d.colours}
    base = on_marker(d)
    need(not d.other_colour, 'I can stack the red, green and blue cube.')
    need(base and len(colours) <= 2, 'Which cube on which one? For example, put the red cube on the blue cube.')
    top = colours - {base}
    if top:
        return [Command('stack', f'{top.pop()}_cube {base}_cube')]
    return [Command('stack', f'{base}_cube')]       # the cube in the hand goes on this one


def one_direction(d, answer):
    need(d.directions, answer)
    need(len(d.directions) == 1, 'One direction at a time, please.')
    return next(iter(d.directions))


def move(d):
    if d.joint or d.unit == 'degree':
        return turn(d)
    if d.flags & {'slow', 'speed'} and not d.unit:          # "slow down"
        return speed('slower')(d)
    need(not d.colours and not names_box(d) and 'wall' not in d.flags, AGAIN_PLEASE)
    need(d.directions, 'Move where? Say left, right, forward, back, up or down.')
    ways = sorted(d.directions)
    offset = [sum(DIRECTIONS[w][i] for w in ways) for i in range(3)]
    need(len(ways) == 1 or len(ways) == 2 and sum(map(abs, offset)) == 2, 'One direction at a time, please.')
    need(len(d.words) > 1, 'Move where? For example, move left ten centimetres.')
    need(not d.bad_amount, 'How far? Please say it in centimetres.')
    need(not intent_model().not_about_moving(d.words) or d.unit, AGAIN_PLEASE)     # "tidy up"
    distance = d.amount * UNITS[d.unit] if d.unit else LITTLE['cm'] if 'little' in d.flags else DEFAULT_DISTANCE
    return [Command('move_by', '', tuple(round(distance * v, 6) for v in offset))]


def turn(d):
    joint = d.joint or ('joint_6' if d.flags & {'hand', 'gripper'} else None)
    need(joint != 'unknown', 'I have joints one to six.')
    need(joint, 'Turn what? For example, turn the base left thirty degrees.')
    signs = JOINT_SIGNS[joint]
    direction = one_direction(d, f"Which way? The {JOINT_NAMES[joint]} can turn {' or '.join(signs)}.")
    need(direction in signs, f"The {JOINT_NAMES[joint]} can only turn {' or '.join(signs)}.")
    need(not d.bad_amount and d.unit in (None, 'degree'), 'How far? Please say it in degrees.')
    angle = math.radians(d.amount) if d.unit else LITTLE['degree'] if 'little' in d.flags else DEFAULT_ANGLE
    return [Command('move_joint', joint, (round(signs[direction] * angle, 6),))]


def by_word(d, yes, no, otherwise):
    """Opposite commands look alike to the classifier, so a clear word decides."""
    if yes in d.flags and no in d.flags:
        raise Unclear(AGAIN_PLEASE)
    return True if yes in d.flags else False if no in d.flags else otherwise


def gripper(guess):
    def build(d):
        what = 'open' if by_word(d, 'open', 'close', guess == 'open') else 'close'
        short = d.flags & {'open', 'close'} and len(d.words) <= 2 and d.words[-1].text in (fold('it'), fold('up'), fold('wide'))       # "open up"
        need(short or d.flags & {'hand', 'gripper'} or {'let', 'go'} <= {w.text for w in d.words} and len(d.words) < 4,
             f'{what.capitalize()} what? I can {what} the gripper.')
        need(d.flags & {'open', 'close'} or intent_model().sureness(d.words) >= 0.7, AGAIN_PLEASE)
        return [Command('gripper', what)]
    return build


def wall(guess):
    def build(d):
        what = 'remove' if 'remove' in d.flags else guess
        if 'wall' not in d.flags and names_box(d):
            return push(d)
        need('wall' in d.flags, 'I can add or remove a wall on the table.')
        need(what == 'add' or not d.colours, 'I can add or remove a wall on the table.')
        return [Command('wall', f'add {place_name(d) or "middle"}' if what == 'add' else 'remove')]
    return build


def speed(guess):
    def build(d):
        up = {'fast', 'more'} & d.flags or {'speed'} <= d.flags and 'up' in d.directions
        down = {'slow', 'less'} & d.flags
        up = up and 'less' not in d.flags
        down = down or 'speed' in d.flags and 'down' in d.directions and not up
        texts = {w.text for w in d.words}
        if 'negation' in d.flags or 'no' in texts or 'tu' in texts or texts & VERY and texts & IS:       # "too fast", "itna tez kyun"
            up, down = down, up
        need(not (up and down), AGAIN_PLEASE)
        need(up or down or d.flags & {'speed'} or d.words[0].text == 'aram', AGAIN_PLEASE)
        need(not intent_model().unknown(d.words), AGAIN_PLEASE)
        return [Command('set_speed', 'faster' if up else 'slower' if down else guess)]
    return build


def draw(d):
    shapes = d.flags & set(SHAPES)
    if len(shapes) > 1:             # "a circular shape eight"
        shapes -= {'circle'}
    need(len(shapes) == 1, 'I can draw a circle, a square, a triangle, a star or an eight.')
    need(not ('bigger' in d.flags and 'smaller' in d.flags), AGAIN_PLEASE)
    need(not d.bad_amount or not d.unit and shapes == {'eight'}, 'How big? Please say it in centimetres.')
    if d.unit:
        need(d.unit != 'degree', 'How big? Please say it in centimetres.')
        return [Command('draw', shapes.pop(), (round(d.amount * UNITS[d.unit], 6),))]
    size = 'bigger' if 'bigger' in d.flags else 'smaller' if d.flags & {'smaller', 'little'} else ''
    return [Command('draw', f'{shapes.pop()} {size}'.strip())]


# --- several things on the table -------------------------------------------------------------------

def relation(d):
    """(next_to / left_of ..., position of the word, position of the thing it refers to) or None."""
    for i, word in enumerate(d.words):
        flag, way = word.get('flag'), word.get('direction')
        if word.text == fold('next') and [w.text for w in d.words[i + 1:i + 2]] != ['to']:       # "your next job"
            continue
        if flag == 'together' and i and d.words[i - 1].text == 'ke':        # "neele ke saath"
            flag = 'near'
        where = {'near': 'next_to', 'behind': 'behind', 'front': 'front_of'}.get(flag) or \
            {'left': 'left_of', 'right': 'right_of', 'back': 'behind', 'forward': 'front_of'}.get(way)
        if where is None:
            continue
        before = [w.text for w in d.words[:i]]
        if flag in ('behind', 'front', 'near') and not word.hindi or 'of' in [w.text for w in d.words[i + 1:i + 4]]:
            after = (j for j in range(i + 1, len(d.words)) if refers(d.words[j]))       # "left of the red cube"
        elif set(before) & {'ke', 'ki', 'se'}:
            after = (j for j in reversed(range(i)) if refers(d.words[j]))               # "laal cube ke left mein"
        else:
            continue
        thing = next(after, None)
        if thing is not None:
            return where, i, thing
    words = [w.text for w in d.words]
    if d.unit and ('avay' in words or 'from' in words or 'dur' in words) and len(d.colours) == 2:
        return 'next_to', len(words), d.colours[0 if 'dur' in words and not words.count('se') else 1][0]
    return None


def refers(word):
    return word.get('colour') or word.get('flag') in ('wall', 'obstacle') or word.text == BOX or word.get('other_colour') == 'yellow'


def put_at(d):
    found = relation(d)
    if not found and len(d.colours) == 2 and ('up' in d.directions or d.flags & {'on_hindi', 'on_english'}):
        return stack(d)
    if not found and len(d.colours) == 1 and on_marker(d):
        return stack(d)
    need(found, 'Next to what? Say for example, next to the blue cube.')
    where, _, at = found
    word = d.words[at]
    thing = word.get('colour') + '_cube' if word.get('colour') else 'wall' if word.get('flag') == 'wall' else 'obstacle'
    others = {c for i, c in d.colours if i != at}
    need(len(others) <= 1 and not (others and others == {word.get('colour')}), 'One cube at a time, please. Red, green or blue?')
    need(not d.other_colour or thing == 'obstacle', f'I do not have a {d.other_colour} cube. I can take red, green or blue.')
    need(not d.bad_amount and d.unit != 'degree', 'How far? Please say it in centimetres.')
    cube = f'{others.pop()}_cube ' if others else ''
    need(cube or not intent_model().unknown(d.words), AGAIN_PLEASE)
    return [Command('put_at', f'{cube}{where} {thing}', (round(d.amount * UNITS[d.unit], 6),) if d.unit else ())]


def swap(d):
    colours = {c for _, c in d.colours}
    need(not d.other_colour and len(colours) == 2, 'Which two cubes? For example, swap the red and the blue cube.')
    return [Command('swap', ' '.join(f'{c}_cube' for c in ('red', 'green', 'blue') if c in colours))]


def together(action):
    """Something with all three cubes: a tower or a line."""
    def build(d):
        need(d.flags & {'cube', 'all', action.removesuffix('_up')}, AGAIN_PLEASE)
        need(not intent_model().unknown(d.words), AGAIN_PLEASE)
        return [Command(action)]
    return build


def push(d):
    thing = thing_named(d, '') if d.colours else 'obstacle' if d.flags & {'obstacle', 'cube'} else None
    need(thing and (d.other_colour in (None, 'yellow')), 'Push what? I can push the yellow box or a cube.')
    need(not d.bad_amount and d.unit != 'degree', 'How far? Please say it in centimetres.')
    ways = d.directions & {'left', 'right'} or d.directions & {'forward', 'back'}
    texts = [w.text for w in d.words]
    if not ways and texts[-2:] == [fold('away'), fold('from')]:         # "away from you": "you" is a filler word
        ways = {'forward'}
    elif not ways and {fold('closer'), fold('nearer')} & set(texts) and 'me' not in texts:
        ways = {'back'}
    need(len(ways) <= 1, 'One direction at a time, please.')
    need(ways or d.flags & {'out_of_way', 'remove'}, 'Push it where? Left, right, forward or back?')
    need(not intent_model().unknown(d.words), AGAIN_PLEASE)
    aside = 'out_of_way' in d.flags and not ways
    return [Command('push', f'{thing} {"aside" if aside or not ways else ways.pop()}',
                    (round(d.amount * UNITS[d.unit], 6),) if d.unit else ())]


def point(d):
    return [Command('point_at', thing_named(d, 'Point at what? At a cube, the wall or the box?'))]


def where(d):
    if not d.colours and 'cube' in d.flags and not names_box(d) and not any(w.text == BOX for w in d.words):
        return [Command('answer', 'table')]                 # "where are the cubes"
    return [Command('answer', f"where {thing_named(d, AGAIN_PLEASE)}")]


def question(about, flags):
    def build(d):
        need(not flags or d.flags & flags or any(w.text in flags for w in d.words), AGAIN_PLEASE)
        need(not intent_model().unknown(d.words), AGAIN_PLEASE)
        return [Command('answer', about)]
    return build


def refine(d):
    size = d.flags & {'bigger', 'smaller'}
    need(len(size) == 1 and not intent_model().unknown(d.words), AGAIN_PLEASE)
    return [Command('refine', size.pop())]


def home(d):
    need('home' in d.flags or any(w.text in START for w in d.words), AGAIN_PLEASE)
    need(not intent_model().unknown(d.words), AGAIN_PLEASE)
    return [Command('go_to_pose', 'home')]


def previous(d):
    need(not d.directions - {'back'} and not intent_model().unknown(d.words), AGAIN_PLEASE)
    return [Command('go_to_pose', 'previous')]


def wave(d):
    need(d.flags & {'wave', 'hand', 'greet', 'shake_hand'}, AGAIN_PLEASE)
    return [Command('wave')]


def skill(action):
    def build(d):
        if action == 'learn' and not d.skills:
            return [Command('learn', names.new_name(d.words))]
        need(d.skills, 'Which skill do you mean? For example, wave, dance or sweep.')
        need(len(set(d.skills)) == 1 or d.skills[-1] == 'draw', 'One skill at a time, please.')
        need(not d.other_colour, 'I have a red, a green and a blue cube.')
        need(len(d.colours) <= 1, 'One cube at a time, please. Red, green or blue?')
        cube = ((d.colours[0][1] + '_cube',) if d.colours and action == 'do' else ())
        return [Command(action, d.skills[0], cube)]
    return build


def simple(flags, answer, *command):
    """A command without details. Needs one of the flags."""
    def build(d):
        need(not flags or d.flags & flags, answer)
        need(not intent_model().unknown(d.words), AGAIN_PLEASE)
        return [Command(*command)]
    return build


BUILD = {
    'home': home,
    'upright': simple({'upright'}, AGAIN_PLEASE, 'go_to_pose', 'upright'),
    'move': move, 'turn': turn, 'open': gripper('open'), 'close': gripper('close'),
    'pick': pick, 'place': place, 'stack': place, 'draw': draw, 'wave': wave,
    'faster': speed('faster'), 'slower': speed('slower'),
    'repeat': simple(set(), '', 'repeat'), 'help': simple(set(), '', 'help'),
    'wall_add': wall('add'), 'wall_remove': wall('remove'),
    'learn': skill('learn'), 'do': skill('do'), 'practise': skill('practise'),
    'save': simple(set(), '', 'save'), 'forget': simple(set(), '', 'forget'),
    'put_at': put_at, 'swap': swap, 'tower': together('tower'), 'line_up': together('line_up'), 'push': push, 'point': point,
    'where': where, 'holding': question('holding', {'hand', 'gripper', 'cube', 'what', 'hold', 'holding', 'caring'}),
    'table': question('table', {fold(w) for w in 'table tebal mej मेज़ see around front saamne samne'.split()} | {'cube', 'front', 'what'}),
    'last': question('last', set()), 'previous': previous, 'refine': refine,
}
__all__ = ['parse', 'SKILL_NAMES', 'understand', 'Unclear']
