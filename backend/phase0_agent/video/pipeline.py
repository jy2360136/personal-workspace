from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..adapter import ModelAdapter
from ..agent_runner import ExecutionContext, ExecutionResult, JobExecutor
from ..config import AgentAppConfig
from .analysis import TranscriptAnalyzer, render_analysis_markdown
from .asr import ASRAdapter
from .media import YtDlpMediaService, detect_platform
from .models import Transcript, TranscriptSegment, VideoAnalysis, VideoMetadata
from .subtitles import PlatformSubtitleService
from .writer import FeishuVideoWriter


class VideoPipeline(JobExecutor):
    def __init__(
        self,
        *,
        config: AgentAppConfig,
        model_adapter: ModelAdapter,
        media: YtDlpMediaService | None = None,
        subtitle_service: PlatformSubtitleService | None = None,
        asr_adapter: ASRAdapter | None = None,
        writer: FeishuVideoWriter | None = None,
    ) -> None:
        self._config = config
        self._media = media or YtDlpMediaService(cookies_file=config.video.cookies_file)
        self._subtitles = subtitle_service or PlatformSubtitleService(self._media, cookies_file=config.video.cookies_file)
        self._asr = asr_adapter
        self._writer = writer or FeishuVideoWriter(config)
        self._analyzer = TranscriptAnalyzer(
            model_adapter,
            chunk_chars=config.video.summary_chunk_chars,
            max_output_tokens=config.video.summary_max_output_tokens,
        )

    def execute(self, context: ExecutionContext) -> ExecutionResult:
        source_url, focus = _parse_job_input(context.job.input_content)
        if detect_platform(source_url) not in {"bilibili", "youtube"}:
            raise ValueError("video job requires a Bilibili or YouTube URL")
        work_dir = self._config.agent.work_root / context.job.job_id
        dirs = _prepare_dirs(work_dir)
        completed = _completed_stages(context)

        context.update_stage("video_probe", 5)
        metadata = self._load_or_probe(context, dirs, source_url, completed)
        completed.add("video_probe")
        context.checkpoint("video_probe", 15, artifact_type="json", artifact=str(dirs["input"] / "metadata.json"), metadata={"completed_stages": sorted(completed), "title": metadata.title})

        transcript = self._load_or_fetch_transcript(context, dirs, metadata, completed)
        transcript_markdown = transcript.to_markdown(metadata.title)
        completed.add(transcript.source)
        context.checkpoint(transcript.source, 65, artifact_type="markdown", artifact=str(dirs["transcript"] / "transcript.md"), metadata={"completed_stages": sorted(completed), "segments": len(transcript.segments)})

        context.update_stage("analysis", 70)
        analysis = self._load_or_analyze(context, dirs, metadata, transcript, completed, focus)
        analysis_markdown = (dirs["output"] / "analysis.md").read_text(encoding="utf-8")
        study_document = self._document_url(context, "study_document") or self._document_url(context, "analysis_document")
        if not study_document:
            study_document = self._writer.create_study_document(
                metadata=metadata,
                transcript_markdown=transcript_markdown,
                analysis_markdown=analysis_markdown,
            )
        completed.add("analysis")
        context.checkpoint("analysis", 85, artifact_type="document", artifact=study_document, metadata={"completed_stages": sorted(completed), "study_document": study_document})

        context.update_stage("feishu_writeback", 90)
        writeback = self._load_or_writeback(context, dirs, metadata, transcript, analysis, completed, study_document)
        completed.add("feishu_writeback")
        context.checkpoint("feishu_writeback", 98, artifact_type="document", artifact=writeback["study_document"], metadata={"completed_stages": sorted(completed), **writeback})
        return ExecutionResult(result_document=writeback["study_document"], metadata={"video_id": metadata.video_id, **writeback})

    def _load_or_probe(self, context: ExecutionContext, dirs: dict[str, Path], source_url: str, completed: set[str]) -> VideoMetadata:
        path = dirs["input"] / "metadata.json"
        if "video_probe" in completed and path.exists():
            return _metadata_from_dict(json.loads(path.read_text(encoding="utf-8")))
        context.ensure_active()
        metadata = self._media.probe(source_url)
        path.write_text(json.dumps(_metadata_to_dict(metadata), ensure_ascii=False, indent=2), encoding="utf-8")
        return metadata

    def _load_or_fetch_transcript(self, context: ExecutionContext, dirs: dict[str, Path], metadata: VideoMetadata, completed: set[str]) -> Transcript:
        path = dirs["transcript"] / "transcript.json"
        if path.exists():
            return _transcript_from_dict(json.loads(path.read_text(encoding="utf-8")))
        if self._config.video.prefer_platform_subtitles:
            context.update_stage("platform_subtitle", 25)
            context.ensure_active()
            subtitle = self._subtitles.fetch(metadata)
            if subtitle and subtitle.segments:
                _save_transcript(path, dirs["transcript"] / "transcript.md", subtitle, metadata.title)
                return subtitle
        self._ensure_asr()
        audio_candidates = [
            item
            for item in dirs["audio"].glob("audio.*")
            if item.is_file() and item.stat().st_size > 0
        ]
        if audio_candidates:
            audio_path = sorted(
                audio_candidates,
                key=lambda item: (item.suffix.lower() != ".mp3", item.name),
            )[0]
        else:
            context.update_stage("audio_download", 30)
            context.ensure_active()
            audio_path = self._media.download_audio(metadata.url, dirs["audio"])
        context.checkpoint("audio_download", 45, artifact_type="audio", artifact=str(audio_path), metadata={"completed_stages": sorted(completed | {"audio_download"})})
        context.update_stage("asr", 50)
        context.ensure_active()
        transcript = self._asr.transcribe(audio_path, duration=metadata.duration)
        if not transcript.segments:
            raise RuntimeError("ASR returned no transcript segments")
        _save_transcript(path, dirs["transcript"] / "transcript.md", transcript, metadata.title)
        return transcript

    def _load_or_analyze(self, context: ExecutionContext, dirs: dict[str, Path], metadata: VideoMetadata, transcript: Transcript, completed: set[str], focus: str) -> VideoAnalysis:
        path = dirs["output"] / "analysis.json"
        if "analysis" in completed and path.exists():
            return _analysis_from_dict(json.loads(path.read_text(encoding="utf-8")))
        context.ensure_active()
        if focus:
            metadata = VideoMetadata(**{**metadata.__dict__, "description": f"{metadata.description}\n用户关注：{focus}".strip()})
        analysis = self._analyzer.analyze(metadata, transcript)
        path.write_text(json.dumps(_analysis_to_dict(analysis), ensure_ascii=False, indent=2), encoding="utf-8")
        (dirs["output"] / "analysis.md").write_text(render_analysis_markdown(metadata, transcript, analysis), encoding="utf-8")
        return analysis

    def _load_or_writeback(self, context: ExecutionContext, dirs: dict[str, Path], metadata: VideoMetadata, transcript: Transcript, analysis: VideoAnalysis, completed: set[str], study_document: str) -> dict[str, Any]:
        marker = dirs["output"] / "writeback.json"
        if "feishu_writeback" in completed and marker.exists():
            return json.loads(marker.read_text(encoding="utf-8"))
        context.ensure_active()
        inbox_id = ""
        try:
            payload = json.loads(context.job.input_content)
            if isinstance(payload, dict):
                inbox_id = str(payload.get("inbox_id") or "").strip()
        except (json.JSONDecodeError, TypeError):
            pass
        result = self._writer.write(
            metadata=metadata,
            transcript=transcript,
            analysis=analysis,
            transcript_markdown=transcript.to_markdown(metadata.title),
            analysis_markdown=(dirs["output"] / "analysis.md").read_text(encoding="utf-8"),
            job_id=context.job.job_id,
            inbox_id=inbox_id,
            study_document=study_document,
        )
        marker.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result

    def _document_url(self, context: ExecutionContext, key: str) -> str:
        metadata = context.job.checkpoint.get("metadata")
        value = metadata.get(key) if isinstance(metadata, dict) else None
        return str(value).strip() if value else ""

    def _ensure_asr(self) -> None:
        if self._asr is None:
            from .asr import create_asr_adapter

            self._asr = create_asr_adapter(self._config.video)

def _parse_job_input(value: str) -> tuple[str, str]:
    text = value.strip()
    if text.startswith("{"):
        try:
            payload = json.loads(text)
            if isinstance(payload, dict) and payload.get("url"):
                return str(payload["url"]).strip(), str(payload.get("focus") or "").strip()
        except json.JSONDecodeError:
            pass
    return text, ""


def _prepare_dirs(work_dir: Path) -> dict[str, Path]:
    paths = {
        "root": work_dir,
        "input": work_dir / "input",
        "audio": work_dir / "audio",
        "transcript": work_dir / "transcript",
        "output": work_dir / "output",
        "checkpoint": work_dir / "checkpoint",
    }
    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)
    return paths


def _completed_stages(context: ExecutionContext) -> set[str]:
    metadata = context.job.checkpoint.get("metadata")
    stages = metadata.get("completed_stages") if isinstance(metadata, dict) else None
    return {str(item) for item in stages if item} if isinstance(stages, list) else set()


def _metadata_to_dict(metadata: VideoMetadata) -> dict[str, Any]:
    return {
        "url": metadata.url,
        "video_id": metadata.video_id,
        "title": metadata.title,
        "platform": metadata.platform,
        "uploader": metadata.uploader,
        "duration": metadata.duration,
        "webpage_url": metadata.webpage_url,
        "thumbnail": metadata.thumbnail,
        "description": metadata.description,
        "raw": metadata.raw,
    }


def _metadata_from_dict(payload: dict[str, Any]) -> VideoMetadata:
    return VideoMetadata(
        url=str(payload.get("url") or ""),
        video_id=str(payload.get("video_id") or ""),
        title=str(payload.get("title") or "未命名视频"),
        platform=str(payload.get("platform") or "other"),
        uploader=str(payload.get("uploader") or ""),
        duration=float(payload.get("duration") or 0.0),
        webpage_url=str(payload.get("webpage_url") or ""),
        thumbnail=str(payload.get("thumbnail") or ""),
        description=str(payload.get("description") or ""),
        raw=payload.get("raw") if isinstance(payload.get("raw"), dict) else {},
    )


def _save_transcript(json_path: Path, markdown_path: Path, transcript: Transcript, title: str) -> None:
    json_path.write_text(transcript.to_json(), encoding="utf-8")
    markdown_path.write_text(transcript.to_markdown(title), encoding="utf-8")


def _transcript_from_dict(payload: dict[str, Any]) -> Transcript:
    segments = [
        TranscriptSegment(start=float(item.get("start") or 0.0), end=float(item.get("end") or 0.0), text=str(item.get("text") or ""))
        for item in payload.get("segments", [])
        if isinstance(item, dict) and str(item.get("text") or "").strip()
    ]
    return Transcript(text=str(payload.get("text") or ""), segments=segments, source=str(payload.get("source") or "transcript"), language=payload.get("language"))


def _analysis_to_dict(analysis: VideoAnalysis) -> dict[str, Any]:
    return {
        "one_sentence_summary": analysis.one_sentence_summary,
        "overview": analysis.overview,
        "chapters": analysis.chapters,
        "key_points": analysis.key_points,
        "knowledge_points": analysis.knowledge_points,
        "research_questions": analysis.research_questions,
        "tags": analysis.tags,
        "raw": analysis.raw,
    }


def _analysis_from_dict(payload: dict[str, Any]) -> VideoAnalysis:
    return VideoAnalysis(
        one_sentence_summary=str(payload.get("one_sentence_summary") or ""),
        overview=str(payload.get("overview") or ""),
        chapters=[item for item in payload.get("chapters", []) if isinstance(item, dict)],
        key_points=[item for item in payload.get("key_points", []) if isinstance(item, dict)],
        knowledge_points=[item for item in payload.get("knowledge_points", []) if isinstance(item, dict)],
        research_questions=[item for item in payload.get("research_questions", []) if isinstance(item, dict)],
        tags=[str(item) for item in payload.get("tags", []) if str(item).strip()],
        raw=payload,
    )