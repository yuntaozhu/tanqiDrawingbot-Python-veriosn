import time
from typing import Any, Dict, List
import numpy as np

from src.crud import query_psych_vectors
from src.logger import setup_logger
from src.services import DeepSeekAPI, DoubaoAPI

logger = setup_logger("core.psych_analysis")


def similarity_search_vectors(
    device_token: str,
    query_embedding: List[float],
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    all_entries = query_psych_vectors(device_token)
    if not all_entries or not query_embedding:
        return []

    query_vec = np.array(query_embedding)
    query_norm = np.linalg.norm(query_vec)
    if query_norm < 1e-10:
        return []

    scored_entries = []
    for entry in all_entries:
        entry_embedding = entry.get("embedding")
        if not entry_embedding or len(entry_embedding) != len(query_embedding):
            continue
        entry_vec = np.array(entry_embedding)
        entry_norm = np.linalg.norm(entry_vec)
        if entry_norm < 1e-10:
            continue

        similarity = np.dot(query_vec, entry_vec) / (query_norm * entry_norm)
        scored_entries.append((similarity, entry))

    scored_entries.sort(key=lambda x: x[0], reverse=True)
    return [item[1] for item in scored_entries[:top_k]]


def generate_growths_summary(device_token: str) -> Dict[str, Any]:
    vectors = query_psych_vectors(device_token)
    if not vectors:
        return {
            "summary": "暂无足够数据，快让小朋友和小探宝开始聊天吧！",
            "emotions": [],
            "interests": [],
            "linguistic_score_avg": 0,
            "requires_attention_count": 0,
            "linguistic_trend": [],
            "drawings": [],
            "total_interactions": 0,
        }

    emotions: Dict[str, int] = {}
    interests: Dict[str, int] = {}
    total_ling = 0.0
    attention_count = 0
    drawings = []
    text_logs = []

    vectors_chrono = sorted(vectors, key=lambda x: x["timestamp"])
    linguistic_trend = []

    for v in vectors_chrono:
        metadata = v.get("metadata", {})
        pm = metadata.get("psych_metrics", {})

        for e in pm.get("detected_emotions", []):
            emotions[e] = emotions.get(e, 0) + 1

        for i in pm.get("key_interests", []):
            interests[i] = interests.get(i, 0) + 1

        ling_score = pm.get("linguistic_richness_score", 0.5)
        total_ling += ling_score

        date_str = time.strftime("%m/%d %H:%M", time.localtime(v["timestamp"]))
        linguistic_trend.append({"time": date_str, "score": int(ling_score * 100)})

        if metadata.get("drawing_url"):
            drawings.append({
                "prompt": metadata.get("drawing_prompt", v["child_text"]),
                "url": metadata.get("drawing_url"),
                "timestamp": v["timestamp"],
            })

        if pm.get("requires_attention", False):
            attention_count += 1

        text_logs.append(
            f"儿童: {v['child_text']}\n小探宝: {v['ai_response']}\n"
            f"[情绪: {', '.join(pm.get('detected_emotions', []))}]"
        )

    avg_ling = total_ling / len(vectors) if vectors else 0.0

    deepseek = DeepSeekAPI.get_instance()
    doubao = DoubaoAPI.get_instance()

    logs_joined = "\n---\n".join(text_logs[:15])
    analysis_prompt = f"""
    请根据以下小朋友与智能陪伴玩偶“小探宝”的聊天及绘画记录，撰写一份专业的“儿童成长与行为心理分析报告”。
    记录条数：{len(vectors)}
    聊天记录摘录：
    {logs_joined}
    
    报告要求：
    1. 语气必须专业、温和、充满关怀。
    2. 包含三个部分：
       - 儿童心理与情绪分析（分析小朋友当下的心理底色、性格倾向，如是否有焦虑、充满安全感等）
       - 语言与认知能力发展评估（根据其表达能力、逻辑性，判断其当前的成长里程碑）
       - 启发式家园共育具体指导意见（提供3条切实可行的家庭互动和引导建议）
    3. 语言为中文。
    """

    summary_text = ""
    try:
        if doubao.client:
            res = doubao.client.chat.completions.create(
                model=doubao.audio_model,
                messages=[
                    {"role": "system", "content": "你是一位拥有儿童心理学硕士及十年幼教经验的儿童行为发展评估专家。"},
                    {"role": "user", "content": analysis_prompt},
                ],
                timeout=20,
            )
            summary_text = res.choices[0].message.content
        else:
            raise ValueError("Doubao client unavailable")
    except Exception as doubao_err:
        logger.warning(f"[PSYCH_REPORT] Doubao report failed ({doubao_err}), falling back to DeepSeek.")
        try:
            res = deepseek.generate_text(
                analysis_prompt,
                system_instruction="你是一位拥有儿童心理学及十年幼教经验的行为发展评估专家。",
            )
            summary_text = res.get("text", "")
        except Exception as e:
            logger.error(f"[PSYCH_REPORT] Fallback report failed: {e}")
            summary_text = "分析报告生成失败，请稍后重试。"

    sorted_emotions = sorted(emotions.items(), key=lambda x: x[1], reverse=True)
    sorted_interests = sorted(interests.items(), key=lambda x: x[1], reverse=True)

    return {
        "summary": summary_text,
        "emotions": sorted_emotions[:5],
        "interests": sorted_interests[:6],
        "linguistic_score_avg": int(avg_ling * 100),
        "requires_attention_count": attention_count,
        "linguistic_trend": linguistic_trend[-10:],
        "drawings": drawings[:12],
        "total_interactions": len(vectors),
    }
