"""What the arm says: a short description of each command, and the replies in Hindi.

The other programs answer in English. `in_hindi` translates these sentences with the table below.
"""
from math import degrees
import re

from .commands import DIRECTIONS, JOINTS

HELP = ('I can move, turn, open and close my hand, pick up, place and stack cubes, draw, wave, '
        'and build a wall. What shall I do?')
JOINT_NAMES = {joint: name for name, (joint, _) in reversed(JOINTS.items()) if not name.startswith('joint')}


def describe(command):
    """'pick up the red cube' for Command('pick', 'red_cube')."""
    action, target, values = command.action, command.target.replace('_', ' '), command.values
    if action == 'go_to_pose':
        return 'go home' if target == 'home' else 'stand upright'
    if action == 'move_by':
        size = max(map(abs, values))
        way = next(name for name, d in DIRECTIONS.items() if all(abs(size * a - b) < 1e-9 for a, b in zip(d, values)))
        return f'move {way} {100 * size:g} cm'
    if action == 'move_joint':
        name, signs = JOINT_NAMES[command.target], {j: s for j, s in JOINTS.values()}[command.target]
        way = next(w for w, sign in signs.items() if sign * values[0] > 0)
        return f'turn the {name} {way} {abs(degrees(values[0])):.0f} degrees'
    if action == 'place':
        return 'put it down' + {'': '', 'middle': ' in the middle'}.get(target, f' on the {target}')
    if action == 'stack':
        *top, base = command.target.replace('_cube', '').split()
        return f"put {f'the {top[0]} cube' if top else 'it'} on the {base} cube"
    if action == 'wall':
        word, _, place = target.partition(' ')
        return 'remove the wall' if word == 'remove' else \
            'add a wall ' + ('in the middle' if place == 'middle' else f'on the {place}')
    if action == 'do' and values:
        return f"do {target} at the {values[0].replace('_', ' ')}"
    return {'pick': f'pick up the {target}', 'gripper': f'{target} the gripper', 'draw': f'draw a {target}',
            'set_speed': f'go {target}', 'save': 'save the lesson', 'forget': 'forget the lesson',
            'help': 'say what I can do'}.get(action, f'{action} {target}'.strip())


NAMES = {
    'red cube': 'लाल डिब्बा', 'green cube': 'हरा डिब्बा', 'blue cube': 'नीला डिब्बा', 'obstacle': 'बक्सा',
    'wall left': 'दीवार', 'wall middle': 'दीवार', 'wall right': 'दीवार', 'object': 'चीज़',
    'left': 'बाएँ', 'right': 'दाएँ', 'up': 'ऊपर', 'down': 'नीचे', 'open': 'खोल', 'close': 'बंद कर',
    'base': 'बेस', 'shoulder': 'कंधा', 'elbow': 'कोहनी', 'forearm': 'बाजू', 'wrist': 'कलाई', 'hand': 'हाथ',
    'circle': 'गोला', 'square': 'चौकोर', 'home': 'घर', 'upright': 'सीधा', 'yellow': 'पीला', 'black': 'काला',
    'white': 'सफ़ेद', 'orange': 'नारंगी', 'pink': 'गुलाबी',
}
C = '(.+? cube|obstacle|wall \\w+)'
# English sentence -> Hindi. {0} is the first group of the pattern, translated with NAMES.
HINDI = [(re.compile(pattern), hindi) for pattern, hindi in [
    ('Okay\\.', 'ठीक है।'),
    # done
    ('I am at home\\.', 'मैं घर आ गया।'),
    ('I am at upright\\.', 'मैं सीधा खड़ा हूँ।'),
    ('I am there\\.', 'मैं वहाँ हूँ।'),
    ('Moved\\.', 'हो गया।'),
    ('Turned\\.', 'घुमा दिया।'),
    ('Done\\.', 'हो गया।'),
    ('The gripper is open\\.', 'हाथ खुला है।'),
    ('The gripper is closed\\.', 'हाथ बंद है।'),
    (f'I have the {C}\\.', '{0} उठा लिया।'),
    ('It is on the table\\.', 'रख दिया।'),
    (f'The {C} is on the {C}\\.', '{0} अब {1} के ऊपर है।'),
    ('That was a (circle|square)\\.', 'यह {0} था।'),
    ('Hello!', 'नमस्ते!'),
    ('The wall is there\\.', 'दीवार लगा दी।'),
    ('The wall is gone\\.', 'दीवार हटा दी।'),
    ('Speed (\\d+) percent\\.', 'गति {0} प्रतिशत।'),
    (re.escape(HELP), 'मैं चल सकता हूँ, घूम सकता हूँ, हाथ खोल और बंद कर सकता हूँ, डिब्बे उठा और रख सकता हूँ, '
                      'चित्र बना सकता हूँ और दीवार लगा सकता हूँ। क्या करूँ?'),
    # not possible
    (f'The {C} is already there\\.', 'वहाँ पहले से {0} है।'),
    (f'The {C} is on top of the {C}\\.', '{1} के ऊपर {0} रखा है।'),
    (f'The {C} is not lying on the table\\.', '{0} मेज़ पर नहीं है।'),
    (f'The {C} slipped out of my hand\\.', '{0} मेरे हाथ से फिसल गया।'),
    (f'The {C} fell off\\.', '{0} गिर गया।'),
    (f'I am already holding the {C}\\.', 'मेरे हाथ में पहले से {0} है।'),
    (f'I cannot see the {C}\\.', '{0} नहीं दिख रहा।'),
    ('I am not holding anything\\.', 'मेरे हाथ में कुछ नहीं है।'),
    ('I need my hand free to wave\\. .*', 'हाथ हिलाने के लिए हाथ ख़ाली चाहिए। पहले डिब्बा रखने दो।'),
    ('There is no wall on the table\\.', 'मेज़ पर कोई दीवार नहीं है।'),
    ('There is already a wall\\.', 'दीवार पहले से है।'),
    ('My arm is in that place\\. .*', 'वहाँ मेरा हाथ है। पहले मुझे घर भेजो।'),
    ('That is out of my reach\\.', 'वह मेरी पहुँच से बाहर है।'),
    ('That is past the limit of joint (\\d)\\.', 'जोड़ {0} इतना नहीं घूम सकता।'),
    ('That is too low, I would hit the table\\.', 'यह बहुत नीचे है, मैं मेज़ से टकरा जाऊँगा।'),
    ('I would hit something there\\.', 'वहाँ मैं किसी चीज़ से टकरा जाऊँगा।'),
    ('That path would hit something\\.', 'इस रास्ते में मैं टकरा जाऊँगा।'),
    ('I cannot go there in a straight line\\.', 'मैं वहाँ सीधे नहीं जा सकता।'),
    ('Something is in the way.*', 'रास्ते में कुछ है और दूसरा रास्ता नहीं मिला।'),
    ('I cannot reach my arm\\..*', 'मेरा हाथ जवाब नहीं दे रहा। क्या सिमुलेशन चल रहा है?'),
    ('The simulation did not answer\\.', 'सिमुलेशन ने जवाब नहीं दिया।'),
    # not clear
    ('I did not understand that\\. Please say it again\\.', 'समझ नहीं आया। फिर से बोलिए।'),
    ('I did not hear a command\\.', 'मैंने कोई आदेश नहीं सुना।'),
    ('I only heard half of that\\.', 'मैंने आधी बात ही सुनी।'),
    ('Okay, I will not do that\\.', 'ठीक है, नहीं करूँगा।'),
    ('There is nothing to repeat yet\\.', 'दोहराने के लिए अभी कुछ नहीं है।'),
    ('That is too much at once\\..*', 'एक बार में इतना नहीं। मैं छह काम कर सकता हूँ।'),
    ('Please say learning commands one at a time\\.', 'सीखने के आदेश एक-एक करके बोलिए।'),
    ('Which cube\\? .*', 'कौन सा डिब्बा? लाल, हरा या नीला?'),
    ('One cube at a time.*', 'एक बार में एक डिब्बा। लाल, हरा या नीला?'),
    ('I do not have a (\\w+) cube\\..*', '{0} डिब्बा मेरे पास नहीं है। मैं लाल, हरा या नीला उठा सकता हूँ।'),
    ('I can only pick up the red, green or blue cube\\.|I can take the red, green or blue cube\\.',
     'मैं सिर्फ़ लाल, हरा या नीला डिब्बा उठा सकता हूँ।'),
    ('Put it where\\? .*|I can put it on the left.*', 'कहाँ रखूँ? बाएँ, दाएँ या बीच में?'),
    ('On top of which cube\\? .*', 'किस डिब्बे के ऊपर? लाल, हरा या नीला?'),
    ('Which cube on which one\\?.*|I can stack the red, green and blue cube\\.',
     'कौन सा डिब्बा किसके ऊपर? जैसे, लाल डिब्बा नीले डिब्बे के ऊपर रखो।'),
    ('Move where\\? .*', 'किधर जाऊँ? बाएँ, दाएँ, आगे, पीछे, ऊपर या नीचे?'),
    ('One direction at a time, please\\.', 'एक बार में एक दिशा बोलिए।'),
    ('How far\\? Please say it in centimetres\\.', 'कितना? सेंटीमीटर में बोलिए।'),
    ('How far\\? Please say it in degrees\\.', 'कितना? डिग्री में बोलिए।'),
    ('Turn what\\? .*', 'क्या घुमाऊँ? जैसे, बेस को बाएँ तीस डिग्री घुमाओ।'),
    ('Which way\\? The (\\w+) can turn (\\w+) or (\\w+)\\.', 'किधर? {0} {1} या {2} घूम सकता है।'),
    ('The (\\w+) can only turn (\\w+) or (\\w+)\\.', '{0} सिर्फ़ {1} या {2} घूम सकता है।'),
    ('I have joints one to six\\.', 'मेरे जोड़ एक से छह तक हैं।'),
    ('(Open|Close) what\\? .*', 'क्या {0} दूँ? मैं अपना हाथ {0} सकता हूँ।'),
    ('I can add or remove a wall on the table\\.', 'मैं मेज़ पर दीवार लगा या हटा सकता हूँ।'),
    ('I can draw a circle or a square\\.', 'मैं गोला या चौकोर बना सकता हूँ।'),
    # learning
    ('Show me (\\w+)\\. .*', 'मुझे {0} दिखाओ। हो जाए तो बोलो, सेव करो।'),
    ('I learned (\\w+)\\.|I learned (\\w+) from .*', 'मैंने सीख लिया।'),
    ('I forgot this lesson for (\\w+)\\.', 'मैं यह पाठ भूल गया।'),
    ('That was (\\w+)\\.', 'यह {0} था।'),
    ('I got better at (\\w+)\\. The cost fell by (\\d+) percent\\.', 'मैं {0} में बेहतर हो गया।'),
    ('I found nothing better, so I keep the old way\\.', 'इससे अच्छा तरीका नहीं मिला। पुराना ही रखता हूँ।'),
    ('My new way is not safe.*', 'नया तरीका सुरक्षित नहीं है। पुराना ही रखता हूँ।'),
    ('I have not learned (\\w+) yet\\.', 'मैंने {0} अभी नहीं सीखा।'),
    ('Which skill do you mean\\? .*', 'कौन सा काम? जैसे, wave, dance या sweep.'),
    ('One skill at a time, please\\.', 'एक बार में एक काम।'),
    ('I have a red, a green and a blue cube\\.', 'मेरे पास लाल, हरा और नीला डिब्बा है।'),
    ('We are still in the lesson for (\\w+)\\. .*|Please finish the lesson for (\\w+) first\\.',
     'पहले यह पाठ पूरा करो। बोलो, सेव करो या भूल जाओ।'),
    ('There is no lesson to (save|forget)\\.', 'अभी कोई पाठ नहीं चल रहा।'),
    ('I was not moved, so I did not learn (\\w+)\\.', 'मैं हिला ही नहीं, इसलिए कुछ नहीं सीखा।'),
]]


def in_hindi(text):
    """The Hindi version of a reply. Rare technical messages have none and stay English."""
    for pattern, hindi in HINDI:
        found = pattern.fullmatch(text)
        if found:
            words = [NAMES.get(g.lower(), g) if g else '' for g in found.groups()]
            return hindi.format(*words)
    return text
