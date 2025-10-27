#!/usr/bin/env python3
"""
Context Window Optimizer
Automatically manages Claude Code context windows to preserve research knowledge

Key Success Criteria:
1. Automate context window management
2. Preserve critical knowledge across sessions
3. Intelligent document chunking and summarization
4. Priority-based context loading

Author: Claude Code Hooks Security Research
License: MIT
"""

import os
import json
import hashlib
from pathlib import Path
from typing import Dict, List, Tuple
from datetime import datetime

class ContextOptimizer:
    """Optimizes context window usage for Claude Code sessions"""

    def __init__(self, repo_root: str = None):
        self.repo_root = Path(repo_root or os.getcwd())
        self.context_dir = self.repo_root / '.context'
        self.context_dir.mkdir(exist_ok=True)

        # Context window limits (tokens)
        self.MAX_CONTEXT = 200_000
        self.RESERVED_FOR_RESPONSE = 20_000
        self.AVAILABLE_CONTEXT = self.MAX_CONTEXT - self.RESERVED_FOR_RESPONSE

        # Priority weights
        self.PRIORITY_WEIGHTS = {
            'CRITICAL': 10,
            'HIGH': 5,
            'MEDIUM': 2,
            'LOW': 1
        }

    def analyze_documents(self) -> List[Dict]:
        """
        Analyze all documents in repository and calculate metadata

        Returns:
            List of document metadata dicts
        """
        documents = []

        # Scan all markdown files
        for md_file in self.repo_root.rglob('*.md'):
            if '.git' in str(md_file) or 'node_modules' in str(md_file):
                continue

            doc_info = self._analyze_document(md_file)
            documents.append(doc_info)

        # Sort by priority
        documents.sort(key=lambda d: d['priority_score'], reverse=True)

        return documents

    def _analyze_document(self, file_path: Path) -> Dict:
        """Analyze single document and calculate metadata"""
        content = file_path.read_text(encoding='utf-8', errors='ignore')

        # Estimate token count (rough approximation: 1 token ≈ 4 chars)
        token_estimate = len(content) // 4

        # Calculate priority based on keywords
        priority = self._calculate_priority(content, file_path.name)

        # Extract summary (first 500 chars or first paragraph)
        summary = self._extract_summary(content)

        # Calculate hash for change detection
        content_hash = hashlib.sha256(content.encode()).hexdigest()[:16]

        return {
            'path': str(file_path.relative_to(self.repo_root)),
            'absolute_path': str(file_path),
            'name': file_path.name,
            'size_bytes': len(content),
            'token_estimate': token_estimate,
            'priority': priority,
            'priority_score': self.PRIORITY_WEIGHTS[priority],
            'summary': summary,
            'content_hash': content_hash,
            'last_modified': datetime.fromtimestamp(file_path.stat().st_mtime).isoformat()
        }

    def _calculate_priority(self, content: str, filename: str) -> str:
        """Calculate document priority based on content and filename"""
        content_lower = content.lower()
        filename_lower = filename.lower()

        # CRITICAL: Core documentation, installation, quick references
        critical_keywords = [
            'installation', 'quick start', 'getting started',
            'critical', 'security', 'breaking',
            'readme', 'main', 'index'
        ]
        if any(kw in filename_lower for kw in critical_keywords):
            return 'CRITICAL'

        # HIGH: Implementation guides, API references, migration guides
        high_keywords = [
            'implementation', 'guide', 'reference', 'api',
            'migration', 'deployment', 'production'
        ]
        if any(kw in filename_lower for kw in high_keywords) or \
           any(kw in content_lower for kw in ['## implementation', '## deployment', 'step-by-step']):
            return 'HIGH'

        # MEDIUM: Research, analysis, examples
        medium_keywords = [
            'research', 'analysis', 'example', 'tutorial',
            'case study', 'benchmark'
        ]
        if any(kw in filename_lower for kw in medium_keywords):
            return 'MEDIUM'

        # LOW: Everything else
        return 'LOW'

    def _extract_summary(self, content: str, max_chars: int = 500) -> str:
        """Extract document summary from content"""
        # Try to get first paragraph after title
        lines = content.split('\n')
        summary_lines = []
        skip_title = True

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Skip markdown title
            if skip_title and line.startswith('#'):
                summary_lines.append(line)
                skip_title = False
                continue

            # Collect until we hit max chars
            summary_lines.append(line)
            current_summary = ' '.join(summary_lines)
            if len(current_summary) >= max_chars:
                break

        summary = ' '.join(summary_lines)[:max_chars]
        if len(summary) < len(' '.join(summary_lines)):
            summary += '...'

        return summary

    def create_context_manifest(self) -> Dict:
        """
        Create manifest of all documents with priority ranking

        Returns:
            Context manifest dict
        """
        documents = self.analyze_documents()

        # Calculate total tokens
        total_tokens = sum(d['token_estimate'] for d in documents)

        # Determine what fits in context
        in_context = []
        out_of_context = []
        current_tokens = 0

        for doc in documents:
            if current_tokens + doc['token_estimate'] <= self.AVAILABLE_CONTEXT:
                in_context.append(doc)
                current_tokens += doc['token_estimate']
            else:
                out_of_context.append(doc)

        manifest = {
            'generated_at': datetime.now().isoformat(),
            'repo_root': str(self.repo_root),
            'total_documents': len(documents),
            'total_tokens_estimate': total_tokens,
            'available_context': self.AVAILABLE_CONTEXT,
            'in_context': {
                'count': len(in_context),
                'tokens': current_tokens,
                'utilization_percent': round(current_tokens / self.AVAILABLE_CONTEXT * 100, 2),
                'documents': in_context
            },
            'out_of_context': {
                'count': len(out_of_context),
                'tokens': sum(d['token_estimate'] for d in out_of_context),
                'documents': out_of_context
            }
        }

        # Save manifest
        manifest_path = self.context_dir / 'context_manifest.json'
        with open(manifest_path, 'w') as f:
            json.dump(manifest, f, indent=2)

        print(f"✅ Context manifest created: {manifest_path}")

        return manifest

    def generate_context_loader(self, manifest: Dict = None) -> str:
        """
        Generate a Claude Code command to load optimal context

        Returns:
            Claude Code /context command
        """
        if manifest is None:
            manifest = self.create_context_manifest()

        # Generate /context command with priority files
        in_context_files = manifest['in_context']['documents']

        context_command = "# Claude Code Context Loader\n"
        context_command += "# Auto-generated by Context Optimizer\n\n"
        context_command += f"# Utilization: {manifest['in_context']['utilization_percent']}% "
        context_command += f"({manifest['in_context']['tokens']:,} / {self.AVAILABLE_CONTEXT:,} tokens)\n\n"

        # Group by priority
        by_priority = {}
        for doc in in_context_files:
            priority = doc['priority']
            if priority not in by_priority:
                by_priority[priority] = []
            by_priority[priority].append(doc)

        # Generate context commands
        for priority in ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']:
            if priority not in by_priority:
                continue

            docs = by_priority[priority]
            context_command += f"\n## {priority} Priority ({len(docs)} files)\n\n"

            for doc in docs:
                # Add summary as comment
                context_command += f"# {doc['name']} - {doc['summary'][:100]}\n"
                context_command += f"/context {doc['path']}\n\n"

        # Save context loader script
        loader_path = self.context_dir / 'load_context.txt'
        with open(loader_path, 'w') as f:
            f.write(context_command)

        print(f"✅ Context loader generated: {loader_path}")
        print(f"\n📊 Context Statistics:")
        print(f"   Total documents: {manifest['total_documents']}")
        print(f"   In context: {manifest['in_context']['count']} ({manifest['in_context']['utilization_percent']}%)")
        print(f"   Out of context: {manifest['out_of_context']['count']}")

        return context_command

    def create_condensed_knowledge_base(self) -> str:
        """
        Create condensed version of all research for quick reference

        Returns:
            Path to condensed knowledge base
        """
        documents = self.analyze_documents()

        kb_content = "# 📚 CONDENSED KNOWLEDGE BASE\n"
        kb_content += f"## Auto-generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        kb_content += "**Purpose:** Quick reference of all research findings and documentation\n\n"
        kb_content += "---\n\n"

        # Create condensed summary for each priority level
        for priority in ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']:
            priority_docs = [d for d in documents if d['priority'] == priority]
            if not priority_docs:
                continue

            kb_content += f"## {priority} Priority Documents ({len(priority_docs)} files)\n\n"

            for doc in priority_docs:
                kb_content += f"### {doc['name']}\n\n"
                kb_content += f"**Path:** `{doc['path']}`\n"
                kb_content += f"**Size:** {doc['token_estimate']:,} tokens\n"
                kb_content += f"**Summary:** {doc['summary']}\n\n"

        # Add quick reference section
        kb_content += "\n---\n\n"
        kb_content += "## 🔗 Quick Reference Links\n\n"

        kb_content += "**Core Documentation:**\n"
        for doc in documents:
            if doc['priority'] == 'CRITICAL':
                kb_content += f"- [{doc['name']}]({doc['path']})\n"

        kb_content += "\n**Implementation Guides:**\n"
        for doc in documents:
            if 'implementation' in doc['name'].lower() or 'guide' in doc['name'].lower():
                kb_content += f"- [{doc['name']}]({doc['path']})\n"

        kb_content += "\n**Research:**\n"
        for doc in documents:
            if doc['priority'] in ['MEDIUM', 'LOW'] and 'research' in doc['name'].lower():
                kb_content += f"- [{doc['name']}]({doc['path']})\n"

        # Save condensed knowledge base
        kb_path = self.context_dir / 'KNOWLEDGE_BASE.md'
        with open(kb_path, 'w') as f:
            f.write(kb_content)

        print(f"✅ Condensed knowledge base created: {kb_path}")

        return str(kb_path)

    def generate_session_context(self, session_type: str = 'general') -> List[str]:
        """
        Generate optimal context for specific session types

        Args:
            session_type: Type of session (general, security, implementation, research)

        Returns:
            List of file paths to load
        """
        documents = self.analyze_documents()

        session_priorities = {
            'general': ['README.md', 'QUICK_START.md', 'HOOK_REFERENCE.md'],
            'security': ['HOOKS_AS_REPLACEMENTS.md', 'SECURITY_AUTOMATION_REPORT.md', 'security_guard.py'],
            'implementation': ['HOOKS_AS_REPLACEMENTS.md', 'MIGRATION_GUIDE.md', 'install.sh'],
            'research': ['RESEARCH_SOURCES.md', 'STRATEGIC_IMPLEMENTATION_ANALYSIS.md', 'MCP_SECURITY_LANDSCAPE.md']
        }

        priority_files = session_priorities.get(session_type, session_priorities['general'])

        # Start with priority files
        context_files = []
        current_tokens = 0

        # Add priority files first
        for priority_name in priority_files:
            for doc in documents:
                if doc['name'] == priority_name:
                    if current_tokens + doc['token_estimate'] <= self.AVAILABLE_CONTEXT:
                        context_files.append(doc['path'])
                        current_tokens += doc['token_estimate']
                    break

        # Fill remaining context with high-priority documents
        for doc in documents:
            if doc['path'] in context_files:
                continue

            if current_tokens + doc['token_estimate'] <= self.AVAILABLE_CONTEXT:
                context_files.append(doc['path'])
                current_tokens += doc['token_estimate']
            else:
                break

        print(f"✅ Generated {session_type} session context:")
        print(f"   Files: {len(context_files)}")
        print(f"   Tokens: {current_tokens:,} / {self.AVAILABLE_CONTEXT:,}")
        print(f"   Utilization: {round(current_tokens / self.AVAILABLE_CONTEXT * 100, 2)}%")

        return context_files


def main():
    """Main entry point"""
    import argparse

    parser = argparse.ArgumentParser(description='Optimize Claude Code context windows')
    parser.add_argument('--repo', default='.', help='Repository root path')
    parser.add_argument('--action', choices=['analyze', 'manifest', 'loader', 'condense', 'session'],
                       default='manifest', help='Action to perform')
    parser.add_argument('--session-type', choices=['general', 'security', 'implementation', 'research'],
                       default='general', help='Session type for context loading')

    args = parser.parse_args()

    optimizer = ContextOptimizer(repo_root=args.repo)

    if args.action == 'analyze':
        docs = optimizer.analyze_documents()
        print(f"\n📊 Document Analysis:\n")
        for doc in docs[:10]:  # Show top 10
            print(f"  {doc['priority']:8} {doc['token_estimate']:7,} tokens  {doc['name']}")

    elif args.action == 'manifest':
        optimizer.create_context_manifest()

    elif args.action == 'loader':
        optimizer.generate_context_loader()

    elif args.action == 'condense':
        optimizer.create_condensed_knowledge_base()

    elif args.action == 'session':
        files = optimizer.generate_session_context(args.session_type)
        print(f"\n📋 Context files for {args.session_type} session:\n")
        for f in files:
            print(f"  /context {f}")


if __name__ == "__main__":
    main()
