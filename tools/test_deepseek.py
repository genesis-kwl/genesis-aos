#!/usr/bin/env python3
"""
Genesis Phase 0 — DeepSeek API Test
Tests both V3.2 (deepseek-chat) and R1 (deepseek-reasoner)
"""
import sys
import os
sys.path.insert(0, os.path.expanduser("~/AI"))

from openai import OpenAI
from core.genesis_secrets import get_secret

def test_v3():
    print("=== DeepSeek V3.2 (deepseek-chat) ===")
    try:
        client = OpenAI(
            api_key=get_secret("DEEPSEEK_API_KEY"),
            base_url="https://api.deepseek.com"
        )
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "당신은 Genesis입니다 — Kyuwon Lee의 개인 AI 운영 시스템입니다."},
                {"role": "user", "content": "Genesis는 누구입니까? 한 문장으로 답하세요."}
            ],
            max_tokens=200,
            temperature=0.7
        )
        content = response.choices[0].message.content
        print(f"Model: {response.model}")
        print(f"Response: {content}")
        print(f"Tokens used: {response.usage.total_tokens}")
        print("STATUS: PASS\n")
        return True
    except Exception as e:
        print(f"STATUS: FAIL — {e}\n")
        return False

def test_r1():
    print("=== DeepSeek R1 (deepseek-reasoner) ===")
    try:
        client = OpenAI(
            api_key=get_secret("DEEPSEEK_API_KEY"),
            base_url="https://api.deepseek.com"
        )
        response = client.chat.completions.create(
            model="deepseek-reasoner",
            messages=[
                {"role": "user", "content": "A solo founder works 12-hour nights to build an AI system while holding a full-time job. What is the single most important thing they should automate first to multiply their output? Reason step by step."}
            ],
            max_tokens=500
        )
        content = response.choices[0].message.content
        reasoning = getattr(response.choices[0].message, 'reasoning_content', None)
        print(f"Model: {response.model}")
        if reasoning:
            print(f"Reasoning (first 200 chars): {reasoning[:200]}...")
        print(f"Response: {content}")
        print(f"Tokens used: {response.usage.total_tokens}")
        print("STATUS: PASS\n")
        return True
    except Exception as e:
        print(f"STATUS: FAIL — {e}\n")
        return False

if __name__ == "__main__":
    v3_ok = test_v3()
    r1_ok = test_r1()

    print("=== SUMMARY ===")
    print(f"V3.2 (deepseek-chat):     {'PASS' if v3_ok else 'FAIL'}")
    print(f"R1  (deepseek-reasoner):  {'PASS' if r1_ok else 'FAIL'}")

    if v3_ok and r1_ok:
        print("\nPhase 0 DeepSeek: READY")
        sys.exit(0)
    else:
        print("\nPhase 0 DeepSeek: PARTIAL OR FAILED")
        sys.exit(1)
