"""Collect story steps as fragments (story_parts/<key>.json); merge_story() writes story.json in key order."""
import json, os, glob
HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = os.path.join(HERE, 'story_parts')

def add(key, step):
    os.makedirs(PARTS, exist_ok=True)
    json.dump(step, open(os.path.join(PARTS, key + '.json'), 'w'), indent=1, default=float)

def merge_story():
    steps = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(PARTS, '*.json')))]
    json.dump(steps, open(os.path.join(HERE, 'story.json'), 'w'), indent=1)
    return steps
