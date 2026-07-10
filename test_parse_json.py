import json, re, ast

# Test robust parsing approach
test_cases = [
    "Code block:\n`json\n{\"a\": 1}\n`",
    "{\"items\": [1, 2,],}",
    "{\"a\": 1, \"b\": 2,}",
    "{'a': 1, 'b': 2}",
    "{\"a\": 1} extra stuff",
    "Here is the result:\n{\"a\": 1}\nDone.",
    "{'dimension_scores': [{'score': 1, 'max_score': 30}],}",  # Single quotes + trailing comma
    "{\"a\": null, \"b\": true, \"c\": false}",
    "{\"a\": None, \"b\": True, \"c\": False}",  # Python style
]

def robust_parse_json(text):
    # Extract from code blocks
    m = re.search(r"`(?:json)?\s*([\s\S]*?)`", text)
    if m:
        text = m.group(1)
    
    # Extract outer JSON object
    m = re.search(r"\{[\s\S]*\}", text)
    if m:
        text = m.group(0)
    
    # Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    
    cleaned = text
    
    # Remove trailing commas before ] and }
    cleaned = re.sub(r",\s*([\]}])", r"\1", cleaned)
    
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    
    # Try single quotes -> double quotes
    cleaned_sq = cleaned.replace("'", '"')
    try:
        return json.loads(cleaned_sq)
    except json.JSONDecodeError:
        pass
    
    # Try Python literal eval (handles None, True, False)
    try:
        result = ast.literal_eval(cleaned)
        if isinstance(result, dict):
            # Convert Python types to JSON types
            def convert(v):
                if isinstance(v, bool):
                    return v
                elif v is None:
                    return None
                elif isinstance(v, (int, float)):
                    return v
                elif isinstance(v, str):
                    return v
                elif isinstance(v, (list, tuple)):
                    return [convert(x) for x in v]
                elif isinstance(v, dict):
                    return {k: convert(v) for k, v in v.items()}
                return v
            return convert(result)
    except:
        pass
    
    raise ValueError(f"Cannot parse JSON from: {text[:200]}")

for i, tc in enumerate(test_cases):
    try:
        data = robust_parse_json(tc)
        print(f"Case {i+1}: OK -> {data}")
    except Exception as e:
        print(f"Case {i+1}: FAIL -> {e}")
