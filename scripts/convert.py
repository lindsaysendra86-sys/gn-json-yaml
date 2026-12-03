#!/usr/bin/env python3
"""Offline Shadowrocket VLESS/WS -> Mihomo YAML. Python 3.9+, stdlib only."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import sys
import uuid


class ConversionError(ValueError):
    pass


def object_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ConversionError('JSON 存在重复字段，请提供无歧义的原始导出。')
        result[key] = value
    return result


def read_json(text):
    try:
        return json.loads(text, object_pairs_hook=object_pairs)
    except json.JSONDecodeError:
        raise ConversionError('不是有效 JSON；请复制完整的节点 JSON。') from None


def empty(value):
    return value is None or value == '' or value is False or value == 0 or value == [] or value == {}


def flag(value, field):
    if value is True or (type(value) is int and value == 1):
        return True
    if value is False or (type(value) is int and value == 0):
        return False
    if isinstance(value, str):
        if value.lower() in ('1', 'true'):
            return True
        if value.lower() in ('0', 'false'):
            return False
    raise ConversionError(field + ' 必须是明确的 true/false 或 1/0。')


def text(value, field):
    if not isinstance(value, str) or not value or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ConversionError(field + ' 缺失或包含非法控制字符，请核对原节点。')
    return value


def hostname(value):
    if not isinstance(value, str) or not value or value != value.strip():
        return False
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        pass
    try:
        domain = value.rstrip('.').encode('idna').decode('ascii')
    except UnicodeError:
        return False
    return len(domain) <= 253 and all(re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?', x) for x in domain.split('.'))


def convert(source, tls_state):
    if not isinstance(source, dict):
        raise ConversionError('请提供单个 Shadowrocket 节点 JSON 对象。')
    if str(source.get('type', '')).lower() != 'vless':
        raise ConversionError('本 Skill 仅支持 VLESS，不能更改原节点协议。')
    if str(source.get('obfs', '')).lower() not in ('websocket', 'ws'):
        raise ConversionError('本 Skill 仅支持 WebSocket；请核对传输方式。')
    if tls_state not in ('on', 'off', 'unknown'):
        raise ConversionError('TLS 状态须为 on/off/unknown。')
    declared = None if tls_state == 'unknown' else tls_state == 'on'
    embedded = flag(source['tls'], 'tls') if 'tls' in source else None
    if declared is not None and embedded is not None and declared != embedded:
        raise ConversionError('提供的 TLS 状态与 JSON 冲突，请核对小火箭界面。')
    tls = declared if declared is not None else embedded
    if tls is None:
        raise ConversionError('TLS 状态不明确，请提供小火箭界面的开启或关闭状态。')

    mapped = {'type', 'obfs', 'title', 'host', 'port', 'password', 'path', 'obfsParam', 'tls', 'peer', 'alpn', 'fp', 'udp', 'tfo'}
    metadata = {'uuid', 'created', 'updated', 'flag', 'ping', 'weight'}
    benign = {'plugin': ('', 'none'), 'method': ('', 'none', 'auto'), 'encryption': ('', 'none')}
    for key, value in source.items():
        if key in mapped or key in metadata or empty(value):
            continue
        if key in benign and isinstance(value, str) and value.lower() in benign[key]:
            continue
        raise ConversionError('存在本转换器未支持的非空连接参数，请让 Agent 核对字段：' + key)

    server = source.get('host')
    if not hostname(server):
        raise ConversionError('host 必须是服务器 IP 或域名，不能是 URL 或带端口的地址。')
    port = source.get('port')
    if type(port) is not int and not (isinstance(port, str) and re.fullmatch(r'[0-9]+', port)):
        raise ConversionError('port 必须是整数端口。')
    port = int(port)
    if not 1 <= port <= 65535:
        raise ConversionError('port 必须在 1～65535 范围内。')
    auth = source.get('password')
    if not isinstance(auth, str) or not re.fullmatch(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', auth):
        raise ConversionError('password 不是有效认证 UUID；请核对节点界面的 UUID，不会回退使用记录 uuid。')
    uuid.UUID(auth)
    path = text(source.get('path'), 'path')
    if not path.startswith('/'):
        raise ConversionError('WebSocket path 应以 / 开头，请核对原路径。')
    name = source.get('title') or 'VLESS-WS'
    node = {'name': text(name, 'title'), 'type': 'vless', 'server': server, 'port': port, 'uuid': auth, 'tls': tls, 'network': 'ws', 'ws-opts': {'path': path}}
    headers = source.get('obfsParam')
    if not empty(headers):
        if isinstance(headers, str):
            if headers.lstrip().startswith('{'):
                headers = read_json(headers)
            else:
                if not re.fullmatch(r'(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\])(?::[0-9]{1,5})?', headers):
                    raise ConversionError('obfsParam 不是明确的 Host 或 JSON 请求头对象，请核对。')
                headers = {'Host': headers}
        if not isinstance(headers, dict) or not headers:
            raise ConversionError('obfsParam 必须是 Host 字符串或请求头对象。')
        seen = set()
        for key, value in headers.items():
            if not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", key) or key.lower() in seen:
                raise ConversionError('WebSocket 请求头名称无效或大小写重复。')
            seen.add(key.lower())
            text(value, 'WebSocket 请求头值')
        node['ws-opts']['headers'] = headers
    for key in ('udp', 'tfo'):
        if key in source:
            node[key] = flag(source[key], key)
    for src, dest in [('peer', 'servername'), ('fp', 'client-fingerprint')]:
        if not empty(source.get(src)):
            if not tls:
                raise ConversionError('TLS 已关闭但存在 TLS 参数，请核对字段：' + src)
            node[dest] = text(source[src], src)
    if not empty(source.get('alpn')):
        if not tls:
            raise ConversionError('TLS 已关闭但存在 alpn，请核对。')
        alpn = source['alpn']
        if isinstance(alpn, str):
            alpn = [v.strip() for v in alpn.split(',')]
        if not isinstance(alpn, list) or not alpn:
            raise ConversionError('alpn 应为字符串列表或逗号分隔字符串。')
        node['alpn'] = [text(v, 'alpn') for v in alpn]
    return {'proxies': [node]}


def scalar(value):
    return json.dumps(value, ensure_ascii=False).replace('\u0085', '\\u0085').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')


def yaml_lines(value, indent=0):
    prefix = ' ' * indent
    if isinstance(value, dict):
        for key, child in value.items():
            reserved = {'true', 'false', 'yes', 'no', 'on', 'off', 'null', 'y', 'n'}
            key = key if re.fullmatch(r'[A-Za-z][A-Za-z0-9-]*', key) and key.lower() not in reserved else scalar(key)
            if isinstance(child, (dict, list)):
                yield prefix + key + ':'
                yield from yaml_lines(child, indent + 2)
            else:
                yield prefix + key + ': ' + scalar(child)
    elif isinstance(value, list):
        for child in value:
            if isinstance(child, (dict, list)):
                lines = list(yaml_lines(child, indent + 2))
                yield prefix + '- ' + lines[0].lstrip()
                yield from lines[1:]
            else:
                yield prefix + '- ' + scalar(child)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', default='-', help='UTF-8 JSON file, or - for stdin')
    parser.add_argument('--tls', required=True, choices=['on', 'off', 'unknown'])
    parser.add_argument('--output', required=True, help='New YAML file; never overwrites existing files')
    args = parser.parse_args()
    try:
        raw = sys.stdin.read() if args.input == '-' else Path(args.input).read_text(encoding='utf-8-sig')
        data = convert(read_json(raw.lstrip('\ufeff')), args.tls)
        result = '\n'.join(yaml_lines(data)) + '\n'
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            handle.write(result)
    except ConversionError as error:
        print('需核对：' + str(error), file=sys.stderr)
        return 2
    except FileExistsError:
        print('输出文件已存在，请改用新的文件名。', file=sys.stderr)
        return 2
    except (OSError, UnicodeError):
        print('无法读取输入或写入输出，请核对路径、权限和 UTF-8 编码。', file=sys.stderr)
        return 2
    print('已生成 1 个节点。仅通过转换规则检查；核心校验、Cage 导入与联网均未执行。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
