import sys


def main() -> int:
    try:
        import yaml
    except ImportError:
        print('pyyaml not installed')
        return 2
    path = '.github/workflows/package.yml'
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as error:
        print('YAML ERROR:', error)
        return 1
    print('parsed OK')
    print('top keys:', list(data.keys()))
    print('jobs:', list(data.get('jobs', {}).keys()))
    print("on block:", list((data.get(True) or data.get('on') or {}).keys()))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())