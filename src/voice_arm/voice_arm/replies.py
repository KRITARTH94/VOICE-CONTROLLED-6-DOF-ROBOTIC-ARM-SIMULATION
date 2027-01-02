"""What the arm says: a short description of each command, and the replies in Hindi.

The other programs answer in English. `in_hindi` translates these sentences with the table below.
"""
from math import degrees
import re

from .commands import DIRECTIONS, JOINTS

HELP = ('I can move, turn, open and close my hand, pick up, place, stack, swap and push things, build a tower, '
        'draw, wave, point, and tell you what is on the table. What shall I do?')
JOINT_NAMES = {joint: name for name, (joint, _) in reversed(JOINTS.items()) if not name.startswith('joint')}


RELATIONS = {'next_to': 'next to', 'left_of': 'to the left of', 'right_of': 'to the right of', 'front_of': 'in front of', 'behind': 'behind'}


def describe(command):
    """'pick up the red cube' for Command('pick', 'red_cube'), with "three times" or "slower" if that was asked for."""
    return _describe(command) + (f', {command.pace}' if command.pace else '') + (f', {command.times} times' if command.times > 1 else '')


def thing(name):
    return 'the box' if name == 'obstacle' else f"the {name.replace('_', ' ')}"


def _describe(command):
    action, target, values = command.action, command.target.replace('_', ' '), command.values
    if action == 'go_to_pose':
        return {'home': 'go home', 'upright': 'stand upright'}.get(target, 'go back to where I was')
    if action == 'move_by':
        size = max(map(abs, values))
        ways = [name for name in ('left', 'right', 'up', 'down', 'forward', 'back')
                if sum(a * b for a, b in zip(DIRECTIONS[name], values)) > 1e-9]
        return f"move {' and '.join(ways)} {100 * size:g} cm"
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
    size = f' {100 * values[0]:g} cm' if values and not isinstance(values[0], str) and action in ('put_at', 'push', 'draw') else ''
    if action == 'put_at':
        *cube, where, other = command.target.split()
        return f"put {thing(cube[0]) if cube else 'it'}{size} {RELATIONS[where]} {thing(other)}"
    if action == 'push':
        what, way = command.target.split()
        return f"push {thing(what)} {'out of the way' if way == 'aside' else way}{size}"
    if action == 'swap':
        return 'swap ' + ' and '.join(map(thing, command.target.split()))
    if action == 'draw':
        shape, *bigger = target.split()
        return f"draw a {' '.join([*('big' if b == 'bigger' else 'small' for b in bigger), shape])}{' of' if size else ''}{size}".replace('a eight', 'an eight')
    if action == 'answer':
        return f"say where {thing(command.target.split()[1])} is" if target.startswith('where') else \
            {'holding': 'say what is in my hand', 'table': 'say what is on the table', 'last': 'say what I did last'}[target]
    if action == 'remember':
        return f'remember "{target}": ' + ', then '.join(map(describe, values))
    return {'point_at': f'point at {thing(command.target)}', 'tower': 'build a tower', 'line_up': 'put the cubes in a line',
            'refine': f'make {target}' if ' ' in target else f'make it {target}', 'repeat': 'do that again', 'pick': f'pick up the {target}', 'gripper': f'{target} the gripper', 'draw': f'draw a {target}',
            'set_speed': f'go {target} from now on', 'save': 'save the lesson', 'forget': 'forget the lesson',
            'help': 'say what I can do'}.get(action, f'{action} {target}'.strip())


NAMES = {
    'red cube': 'लाल डिब्बा', 'green cube': 'हरा डिब्बा', 'blue cube': 'नीला डिब्बा', 'obstacle': 'बक्सा',
    'wall left': 'दीवार', 'wall middle': 'दीवार', 'wall right': 'दीवार', 'object': 'चीज़',
    'left': 'बाएँ', 'right': 'दाएँ', 'up': 'ऊपर', 'down': 'नीचे', 'open': 'खोल', 'close': 'बंद कर',
    'base': 'बेस', 'shoulder': 'कंधा', 'elbow': 'कोहनी', 'forearm': 'बाजू', 'wrist': 'कलाई', 'hand': 'हाथ',
    'circle': 'गोला', 'square': 'चौकोर', 'triangle': 'तिकोना', 'star': 'तारा', 'eight': 'आठ', 'home': 'घर', 'box': 'बक्सा', 'wall': 'दीवार',
    'bigger': 'बड़ा', 'smaller': 'छोटा', 'upright': 'सीधा', 'yellow': 'पीला', 'black': 'काला',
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
    ('That was an? (circle|square|triangle|star|eight)\\.', 'यह {0} था।'),
    (f'The {C} is there\\.', '{0} वहाँ रख दिया।'),
    (f'The {C} and the {C} have changed places\\.', '{0} और {1} की जगह बदल दी।'),
    ('The tower is ready\\.', 'टावर तैयार है।'),
    ('The cubes are in a line\\.', 'डिब्बे एक लाइन में हैं।'),
    ('I am back where I was\\.', 'मैं पहले वाली जगह पर आ गया।'),
    (f'That is the ({C}|box|wall)\\.', 'वह {0} है।'),
    ('My hand is empty\\.', 'मेरा हाथ ख़ाली है।'),
    (f'I have the {C} in my hand\\.|The {C} is in my hand\\.', '{0}{1} मेरे हाथ में है।'),
    ('The table is empty\\.', 'मेज़ ख़ाली है।'),
    (f'The ({C}|box|wall) is (.+) centimetres in front of me, straight ahead\\.', '{0} सामने है, {2} सेंटीमीटर दूर।'),
    (f'The ({C}|box|wall) is (.+) centimetres in front of me, (.+) centimetres to the (.+)\\.',
     '{0} मेरे सामने {2} सेंटीमीटर पर है, {3} सेंटीमीटर {4}।'),
    ('On the table I see (.+)\\.', 'मेज़ पर {0} है।'),
    ('Hello!', 'नमस्ते!'),
    ('The wall is there\\.', 'दीवार लगा दी।'),
    ('The wall is gone\\.', 'दीवार हटा दी।'),
    ('Speed (\\d+) percent\\.', 'गति {0} प्रतिशत।'),
    (re.escape(HELP), 'मैं चल सकता हूँ, घूम सकता हूँ, हाथ खोल और बंद कर सकता हूँ, चीज़ें उठा, रख, बदल और धकेल सकता हूँ, '
                      'टावर बना सकता हूँ, चित्र बना सकता हूँ, इशारा कर सकता हूँ और बता सकता हूँ कि मेज़ पर क्या है। क्या करूँ?'),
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
    ('Something is in the way\\. I practise.*', 'रास्ते में कुछ है। मैं बचकर निकलने का अभ्यास करता हूँ।'),
    ('Something is in the way.*', 'रास्ते में कुछ है और दूसरा रास्ता नहीं मिला।'),
    ('I cannot reach my arm\\..*', 'मेरा हाथ जवाब नहीं दे रहा। क्या सिमुलेशन चल रहा है?'),
    ('The simulation did not answer\\.', 'सिमुलेशन ने जवाब नहीं दिया।'),
    ('I have not moved yet\\.', 'मैं अभी हिला नहीं हूँ।'),
    ('There is no box on the table\\.', 'मेज़ पर कोई बक्सा नहीं है।'),
    (f'There is no free place there, next to the ({C}|box|wall)\\.', '{0} के पास जगह ख़ाली नहीं है।'),
    ('There is no free place left on the table\\.', 'मेज़ पर कोई ख़ाली जगह नहीं है।'),
    ('That is too close\\. .*', 'यह बहुत पास है। बीच से बीच तक कम से कम पाँच सेंटीमीटर चाहिए।'),
    (f'The {C} did not stay where I put it\\.', '{0} वहाँ टिका नहीं।'),
    ('I can only swap cubes that stand alone on the table\\.', 'मैं सिर्फ़ मेज़ पर अकेले रखे डिब्बे बदल सकता हूँ।'),
    ('I see no cube that stands on the table\\.', 'मुझे मेज़ पर कोई डिब्बा नहीं दिखता।'),
    ('I could not put the cubes in a line\\.', 'मैं डिब्बों को लाइन में नहीं लगा सका।'),
    ('I cannot point there\\.', 'मैं वहाँ इशारा नहीं कर सकता।'),
    ('I can draw things from 4 to 40 centimetres\\.', 'मैं 4 से 40 सेंटीमीटर तक बना सकता हूँ।'),
    ('I did this: .*', 'मैंने यह किया।'),
    ('I have not done anything yet\\.', 'मैंने अभी कुछ नहीं किया।'),
    ('What shall I change\\? .*', 'क्या बदलूँ? पहले मुझसे कुछ बनवाओ या कोई सीखा हुआ काम करवाओ।'),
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
    ('I can draw a circle, a square.*', 'मैं गोला, चौकोर, तिकोना, तारा या आठ बना सकता हूँ।'),
    ('How big\\? Please say it in centimetres\\.', 'कितना बड़ा? सेंटीमीटर में बोलिए।'),
    (f'I lost the {C} on the way\\.', '{0} रास्ते में मेरे हाथ से गिर गया।'),
    ('Next to what\\? .*', 'किसके पास? जैसे, नीले डिब्बे के पास रखो।'),
    ('One thing at a time, please\\.', 'एक बार में एक चीज़।'),
    ('I can push the box left, right or back, but not forward\\.', 'मैं बक्से को बाएँ, दाएँ या पीछे धकेल सकता हूँ, आगे नहीं।'),
    ('Push it where\\? .*', 'किधर धकेलूँ? बाएँ, दाएँ, आगे या पीछे?'),
    ('Push what\\? .*', 'क्या धकेलूँ? मैं पीला बक्सा या कोई डिब्बा धकेल सकता हूँ।'),
    ('Point at what\\? .*', 'किसकी तरफ़ इशारा करूँ? डिब्बा, दीवार या बक्सा?'),
    ('The yellow box is too wide for my hand.*', 'पीला बक्सा मेरे हाथ के लिए बहुत चौड़ा है, पर मैं उसे धकेल सकता हूँ।'),
    ('What about "(.+)"\\? .*', 'और "{0}" का क्या? दूसरे शब्दों में फिर से बोलिए।'),
    ('When you say that, what shall I do\\? .*', 'जब आप यह कहें, तो मैं क्या करूँ? जैसे, जब मैं कहूँ चाय, तो घर जाओ।'),
    ('Which two cubes\\? .*', 'कौन से दो डिब्बे? जैसे, लाल और नीले डिब्बे की जगह बदलो।'),
    ('(-?[\\d.]+) is not possible there\\. I can do ([\\d.]+) to ([\\d.]+)\\.', '{0} नहीं हो सकता। {1} से {2} तक हो सकता है।'),
    (f'I pushed the ({C}|box)\\.', '{0} धकेल दिया।'),
    ('I pushed it\\. It is (.+) millimetres from where you wanted it\\.', 'धकेल दिया। जहाँ चाहिए था, उससे {0} मिलीमीटर दूर है।'),
    ('It fell over\\.', 'वह गिर गया।'),
    ('I practised (.+) pushes\\. The last one was (.+) millimetres off\\.', 'मैंने {0} बार धकेलने का अभ्यास किया।'),
    (f'The ({C}|box|wall) is in the way\\.', '{0} रास्ते में है।'),
    ('I cannot push it like that\\.|I cannot reach that\\.', 'मैं उसे ऐसे नहीं धकेल सकता।'),
    (f'The {C} does not stand alone on the table\\.', '{0} मेज़ पर अकेला नहीं है।'),
    (f'The ({C}|box|wall) would be too far away there\\.', '{0} वहाँ बहुत दूर हो जाएगा।'),
    # the conversation
    ('Did you mean: (?P<plan>.+)\\?', 'क्या आपका मतलब है: {plan}?'),
    ("Should '(.+)' mean: (?P<plan>.+)\\?", "क्या '{0}' का मतलब है: {plan}?"),
    ('Okay\\. (.+) means: (?P<plan>.+)\\.', 'ठीक है। {0} का मतलब है: {plan}।'),
    ('I learned that\\.(.*)', 'मैंने सीख लिया।'),
    ('Sorry\\. What did you mean\\?', 'माफ़ कीजिए। आपका क्या मतलब था?'),
    ('I have deleted everything that I learned from you\\.', 'आपसे जो भी सीखा था, सब मिटा दिया।'),
    ('Shall I really delete everything that I learned from you\\?', 'क्या मैं सच में वह सब मिटा दूँ जो आपसे सीखा है?'),
    ('Okay\\. I delete nothing\\.', 'ठीक है। मैं कुछ नहीं मिटाता।'),
    ('Okay\\. Please say it in other words\\.', 'ठीक है। कृपया दूसरे शब्दों में कहिए।'),
    ('That already means something.*', 'इसका पहले से एक मतलब है।'),
    ('I did not learn that, because.*', 'यह मैंने नहीं सीखा, वरना मैं दूसरी बातें भूल जाता।'),
    ('I cannot learn that\\.', 'यह मैं नहीं सीख सकता।'),
    ('That sounds like stop\\..*', 'यह रुकने जैसा सुनाई देता है। रुको का मतलब हमेशा रुको है।'),
    ('That name is too short\\..*', 'यह नाम बहुत छोटा है। कोई दूसरा नाम दीजिए।'),
    ('You said (.+?)\\. I do not learn.*', 'आपने {0} कहा। उल्टा मतलब मैं नहीं सीखता।'),
    ('I did this: (?P<plan>.+)\\.', 'मैंने यह किया: {plan}।'),
    ('I have not done anything yet\\.', 'मैंने अभी कुछ नहीं किया।'),
    # learning
    ('I can learn movements\\..*', 'मैं हरकतें सीख सकता हूँ। जैसे कहिए, twirl सीखो, और फिर मुझे चलाइए।'),
    ('How shall I call it\\?.*', 'इसका क्या नाम रखूँ?'),
    ('That name sounds like a command\\..*', 'यह नाम किसी आदेश जैसा है। कोई दूसरा नाम दीजिए।'),
    ('(.+) is no name for a movement\\.', 'यह किसी हरकत का नाम नहीं हो सकता।'),
    ('I cannot do it any faster\\.', 'इससे तेज़ नहीं हो सकता।'),
    ('I can make it bigger.*', 'मैं इसे बड़ा, छोटा, ऊँचा, नीचा, तेज़ या धीमा कर सकता हूँ।'),
    ('That was (.+), around what is in the way\\.', 'यह {0} था, रास्ते की चीज़ से बचकर।'),
    ('Like that I would hit something\\.', 'ऐसे मैं किसी चीज़ से टकरा जाऊँगा।'),
    ('Shall I keep it like that\\?', 'क्या मैं इसे ऐसा ही रखूँ?'),
    ('There is nothing to keep\\.', 'रखने के लिए कुछ नहीं है।'),
    ('I will do (.+) like that from now on\\.', 'अब से मैं {0} ऐसे ही करूँगा।'),
    ('Okay, I keep the old way\\.', 'ठीक है, पुराना ही रखता हूँ।'),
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


# What `describe` says -> Hindi, for questions such as "Did you mean: ...?"
X = '(red cube|green cube|blue cube|box|wall left|wall middle|wall right|wall)'
PLANS = [(re.compile(pattern), hindi) for pattern, hindi in [
    ('go home', 'घर जाना'), ('stand upright', 'सीधा खड़ा होना'), ('go back to where I was', 'पिछली जगह पर जाना'),
    ('move (\\w+) and (\\w+) (.+) cm', '{2} सेंटीमीटर {0} और {1} जाना'), ('move (\\w+) (.+) cm', '{1} सेंटीमीटर {0} जाना'),
    ('turn the (\\w+) (\\w+) (.+) degrees', '{0} को {2} डिग्री {1} घुमाना'),
    ('pick up the (.+ cube)', '{0} उठाना'), ('put it down', 'नीचे रखना'), ('put it down in the middle', 'बीच में रखना'),
    ('put it down on the (left|right)', '{0} रखना'), ('put it on the (\\w+ cube)', 'उसे {0} के ऊपर रखना'),
    ('put the (\\w+ cube) on the (\\w+ cube)', '{0} को {1} के ऊपर रखना'),
    ('remove the wall', 'दीवार हटाना'), ('add a wall in the middle', 'बीच में दीवार लगाना'), ('add a wall on the (\\w+)', '{0} दीवार लगाना'),
    (f'put (it|the .+? cube)(?: (.+) cm)? (next to|to the left of|to the right of|in front of|behind) the {X}', '{0} को {3} {2} रखना, {1}'),
    (f'push the {X} out of the way(.*)', '{0} को रास्ते से हटाना'), (f'push the {X} (\\w+)(?: (.+) cm)?', '{0} को {1} धकेलना, {2}'),
    ('swap the (.+ cube) and the (.+ cube)', '{0} और {1} की जगह बदलना'),
    ('draw an? (?:(big|small) )?(\\w+)(?: of (.+) cm)?', '{0} {1} बनाना, {2}'),
    (f'say where the {X} is', 'बताना कि {0} कहाँ है'), ('say what is in my hand', 'बताना कि हाथ में क्या है'),
    ('say what is on the table', 'बताना कि मेज़ पर क्या है'), ('say what I did last', 'बताना कि मैंने क्या किया'),
    (f'point at the {X}', '{0} की ओर इशारा करना'), ('build a tower', 'टावर बनाना'), ('put the cubes in a line', 'डिब्बों को लाइन में लगाना'),
    ('do that again', 'फिर से करना'), ('(open|close) the gripper', 'हाथ {0}ना'), ('go faster from now on', 'तेज़ चलना'),
    ('go slower from now on', 'धीरे चलना'), ('say what I can do', 'बताना कि मैं क्या कर सकता हूँ'), ('wave', 'हाथ हिलाना'),
    ('do (.+)', '{0} करना'), ('learn (.+)', '{0} सीखना'), ('practise (.+)', '{0} का अभ्यास करना')]]
SMALL_WORDS = {'next to': 'के पास', 'to the left of': 'के बाएँ', 'to the right of': 'के दाएँ', 'in front of': 'के सामने', 'behind': 'के पीछे',
               'it': 'उस', 'big': 'बड़ा', 'small': 'छोटा', 'forward': 'आगे', 'back': 'पीछे', 'slower': 'धीरे से', 'faster': 'तेज़ी से'}


BEFORE_PARTICLE = re.compile('(लाल |हरा |नीला )?(डिब्बा|बक्सा)(?= (को|के|की|से|पर) )')      # "लाल डिब्बे को"


def plan_in_hindi(text):
    """'pick up the red cube, then go home' in Hindi."""
    out = []
    for step in text.split(', then '):
        step, *how = re.split(', (?=slower|faster|\\d+ times)', step)
        for pattern, hindi in PLANS:
            found = pattern.fullmatch(step)
            if found:
                words = [SMALL_WORDS.get(g) or (f'{g} सेंटीमीटर' if f', {{{i}}}' in hindi else translate(g.removeprefix('the '))) if g else ''
                         for i, g in enumerate(found.groups())]
                step = hindi.format(*words).strip(' ,')
                break
        how = [SMALL_WORDS.get(h, h.replace(' times', ' बार')) for h in how]
        out.append(' '.join([*how, step]))
    return ', फिर '.join(out)


def translate(words):
    """'a red cube and a wall' -> the Hindi names."""
    if words.lower() in NAMES:
        return NAMES[words.lower()]
    parts = re.split(r'(, | and )', re.sub(r'\ban? ', '', words))
    return ''.join({' and ': ' और '}.get(p, NAMES.get(p, p)) for p in parts) if len(parts) > 1 else NAMES.get(parts[0], words)


def in_hindi(text):
    """The Hindi version of a reply. Rare technical messages have none and stay English."""
    for pattern, hindi in HINDI:
        found = pattern.fullmatch(text)
        if found:
            words = [translate(g) if g else '' for g in found.groups()]
            plan = found.groupdict().get('plan')
            return BEFORE_PARTICLE.sub(lambda m: m[0].replace('ा', 'े') if m[1] != 'लाल ' else m[0].replace('डिब्बा', 'डिब्बे'),
                                       hindi.format(*words, plan=plan and plan_in_hindi(plan)))
    return text
