#!/usr/bin/env python3
"""
Security Guardian - Main Scanner Engine

Comprehensive security threat detection system for text, commands,
queries, and file paths. Detects prompt injection, sensitive data,
SQL injection, command injection, and path traversal attacks.

Usage:
    from security_scanner import SecurityScanner

    scanner = SecurityScanner()
    result = scanner.comprehensive_scan("text to scan")
    print(result)
"""

import re
import json
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from pathlib import Path

# Import pattern definitions
from utils.patterns import (
    COMPILED_PROMPT_INJECTION,
    COMPILED_SENSITIVE_DATA,
    COMPILED_SQL_INJECTION,
    COMPILED_COMMAND_INJECTION,
    COMPILED_PATH_TRAVERSAL,
    DANGEROUS_PATHS,
    SeverityLevel,
    ThreatType
)


class SecurityScanner:
    """
    Main security scanning engine with multiple detection capabilities.
    """

    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize security scanner.

        Args:
            config_path: Path to configuration JSON file (optional)
        """
        self.config = self._load_config(config_path)
        self.scan_count = 0
        self.threat_count = 0

    def _load_config(self, config_path: Optional[str]) -> Dict:
        """Load configuration from file or use defaults."""
        default_config = {
            'detection': {
                'prompt_injection': {'enabled': True},
                'sensitive_data': {'enabled': True},
                'path_traversal': {'enabled': True, 'allowed_paths': []},
                'sql_injection': {'enabled': True},
                'command_injection': {'enabled': True}
            },
            'logging': {
                'enabled': True,
                'log_path': './security_events.log'
            },
            'behavior': {
                'block_on_critical': False,
                'auto_redact': False
            }
        }

        if config_path and Path(config_path).exists():
            try:
                with open(config_path, 'r') as f:
                    user_config = json.load(f)
                    # Merge with defaults
                    for key in user_config:
                        if key in default_config:
                            default_config[key].update(user_config[key])
                    return default_config
            except Exception as e:
                print(f"Warning: Failed to load config from {config_path}: {e}")
                return default_config

        return default_config

    # ========================================================================
    # CORE DETECTION FUNCTIONS
    # ========================================================================

    def detect_prompt_injection(self, text: str) -> Dict:
        """
        Detect prompt injection attacks.

        Args:
            text: Text to scan

        Returns:
            Dict with detection results
        """
        if not self.config['detection']['prompt_injection']['enabled']:
            return {'enabled': False}

        violations = []
        severity = SeverityLevel.LOW

        for pattern_dict in COMPILED_PROMPT_INJECTION:
            matches = pattern_dict['regex'].finditer(text)
            for match in matches:
                violations.append({
                    'type': ThreatType.PROMPT_INJECTION.value,
                    'description': pattern_dict['description'],
                    'matched_text': match.group(0)[:100],  # Limit to 100 chars
                    'position': match.span(),
                    'severity': pattern_dict['severity'].value
                })
                # Update overall severity to highest found
                if pattern_dict['severity'].value == 'CRITICAL':
                    severity = SeverityLevel.CRITICAL
                elif pattern_dict['severity'].value == 'HIGH' and severity != SeverityLevel.CRITICAL:
                    severity = SeverityLevel.HIGH

        return {
            'threat_detected': len(violations) > 0,
            'violations': violations,
            'severity': severity.value,
            'count': len(violations)
        }

    def scan_sensitive_data(self, text: str, redact: bool = False) -> Dict:
        """
        Scan for sensitive data (API keys, credentials, PII).

        Args:
            text: Text to scan
            redact: If True, return redacted version

        Returns:
            Dict with detection results
        """
        if not self.config['detection']['sensitive_data']['enabled']:
            return {'enabled': False}

        violations = []
        severity = SeverityLevel.LOW
        redacted_text = text

        for pattern_dict in COMPILED_SENSITIVE_DATA:
            matches = pattern_dict['regex'].finditer(text)
            for match in matches:
                matched_str = match.group(0)
                violations.append({
                    'type': ThreatType.SENSITIVE_DATA.value,
                    'description': pattern_dict['description'],
                    'matched_text': matched_str[:20] + '...' if len(matched_str) > 20 else matched_str,
                    'position': match.span(),
                    'severity': pattern_dict['severity'].value
                })

                # Redact if requested
                if redact:
                    redacted_text = redacted_text.replace(
                        matched_str,
                        '[REDACTED-' + pattern_dict['description'].replace(' ', '-').upper() + ']'
                    )

                # Update severity
                if pattern_dict['severity'].value == 'CRITICAL':
                    severity = SeverityLevel.CRITICAL
                elif pattern_dict['severity'].value == 'HIGH' and severity != SeverityLevel.CRITICAL:
                    severity = SeverityLevel.HIGH

        result = {
            'threat_detected': len(violations) > 0,
            'violations': violations,
            'severity': severity.value,
            'count': len(violations)
        }

        if redact:
            result['redacted_text'] = redacted_text

        return result

    def validate_file_path(self, path: str, allowed_paths: Optional[List[str]] = None) -> Dict:
        """
        Validate file path for security (path traversal, dangerous paths).

        Args:
            path: File path to validate
            allowed_paths: List of allowed directory prefixes (whitelist)

        Returns:
            Dict with validation results
        """
        if not self.config['detection']['path_traversal']['enabled']:
            return {'enabled': False}

        violations = []
        severity = SeverityLevel.LOW

        # Check for path traversal patterns
        for pattern_dict in COMPILED_PATH_TRAVERSAL:
            if pattern_dict['regex'].search(path):
                violations.append({
                    'type': ThreatType.PATH_TRAVERSAL.value,
                    'description': pattern_dict['description'],
                    'matched_text': path,
                    'severity': pattern_dict['severity'].value
                })
                severity = SeverityLevel.HIGH

        # Check against dangerous paths
        for dangerous in DANGEROUS_PATHS:
            if path.startswith(dangerous):
                violations.append({
                    'type': ThreatType.PATH_TRAVERSAL.value,
                    'description': f'Access to dangerous path: {dangerous}',
                    'matched_text': path,
                    'severity': SeverityLevel.CRITICAL.value
                })
                severity = SeverityLevel.CRITICAL
                break

        # Check against allowed paths whitelist
        allowed = allowed_paths or self.config['detection']['path_traversal'].get('allowed_paths', [])
        if allowed and not any(path.startswith(allowed_path) for allowed_path in allowed):
            violations.append({
                'type': ThreatType.PATH_TRAVERSAL.value,
                'description': 'Path not in allowed whitelist',
                'matched_text': path,
                'severity': SeverityLevel.MEDIUM.value
            })
            if severity == SeverityLevel.LOW:
                severity = SeverityLevel.MEDIUM

        return {
            'is_safe': len(violations) == 0,
            'violations': violations,
            'severity': severity.value,
            'count': len(violations)
        }

    def detect_sql_injection(self, query: str) -> Dict:
        """
        Detect SQL injection patterns in query string.

        Args:
            query: SQL query or user input to validate

        Returns:
            Dict with detection results
        """
        if not self.config['detection']['sql_injection']['enabled']:
            return {'enabled': False}

        violations = []
        severity = SeverityLevel.LOW

        for pattern_dict in COMPILED_SQL_INJECTION:
            matches = pattern_dict['regex'].finditer(query)
            for match in matches:
                violations.append({
                    'type': ThreatType.SQL_INJECTION.value,
                    'description': pattern_dict['description'],
                    'matched_text': match.group(0)[:100],
                    'position': match.span(),
                    'severity': pattern_dict['severity'].value
                })

                if pattern_dict['severity'].value == 'CRITICAL':
                    severity = SeverityLevel.CRITICAL
                elif pattern_dict['severity'].value == 'HIGH' and severity != SeverityLevel.CRITICAL:
                    severity = SeverityLevel.HIGH

        return {
            'threat_detected': len(violations) > 0,
            'violations': violations,
            'severity': severity.value,
            'count': len(violations)
        }

    def detect_command_injection(self, command: str) -> Dict:
        """
        Detect command injection patterns.

        Args:
            command: Shell command to validate

        Returns:
            Dict with detection results
        """
        if not self.config['detection']['command_injection']['enabled']:
            return {'enabled': False}

        violations = []
        severity = SeverityLevel.LOW

        for pattern_dict in COMPILED_COMMAND_INJECTION:
            matches = pattern_dict['regex'].finditer(command)
            for match in matches:
                violations.append({
                    'type': ThreatType.COMMAND_INJECTION.value,
                    'description': pattern_dict['description'],
                    'matched_text': match.group(0)[:100],
                    'position': match.span(),
                    'severity': pattern_dict['severity'].value
                })

                if pattern_dict['severity'].value == 'CRITICAL':
                    severity = SeverityLevel.CRITICAL
                elif pattern_dict['severity'].value == 'HIGH' and severity != SeverityLevel.CRITICAL:
                    severity = SeverityLevel.HIGH

        return {
            'threat_detected': len(violations) > 0,
            'violations': violations,
            'severity': severity.value,
            'count': len(violations)
        }

    # ========================================================================
    # COMPREHENSIVE SCAN (ALL-IN-ONE)
    # ========================================================================

    def comprehensive_scan(self, text: str, scan_types: Optional[List[str]] = None) -> Dict:
        """
        Run all enabled security scans on text.

        Args:
            text: Text to scan
            scan_types: Specific scans to run (None = all enabled)

        Returns:
            Comprehensive security report
        """
        self.scan_count += 1
        timestamp = datetime.now().isoformat()

        # Determine which scans to run
        all_scans = ['prompt_injection', 'sensitive_data', 'sql_injection', 'command_injection']
        scans_to_run = scan_types if scan_types else all_scans

        # Run all requested scans
        results = {}
        overall_severity = SeverityLevel.LOW
        total_violations = 0

        if 'prompt_injection' in scans_to_run:
            results['prompt_injection'] = self.detect_prompt_injection(text)
            if results['prompt_injection'].get('threat_detected'):
                total_violations += results['prompt_injection']['count']
                self._update_severity(results['prompt_injection']['severity'], overall_severity)

        if 'sensitive_data' in scans_to_run:
            results['sensitive_data'] = self.scan_sensitive_data(text)
            if results['sensitive_data'].get('threat_detected'):
                total_violations += results['sensitive_data']['count']
                self._update_severity(results['sensitive_data']['severity'], overall_severity)

        if 'sql_injection' in scans_to_run:
            results['sql_injection'] = self.detect_sql_injection(text)
            if results['sql_injection'].get('threat_detected'):
                total_violations += results['sql_injection']['count']
                self._update_severity(results['sql_injection']['severity'], overall_severity)

        if 'command_injection' in scans_to_run:
            results['command_injection'] = self.detect_command_injection(text)
            if results['command_injection'].get('threat_detected'):
                total_violations += results['command_injection']['count']
                self._update_severity(results['command_injection']['severity'], overall_severity)

        # Determine final severity
        severity_order = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
        final_severity = 'LOW'
        for category, scan_result in results.items():
            if scan_result.get('threat_detected') and scan_result.get('severity'):
                if severity_order.index(scan_result['severity']) > severity_order.index(final_severity):
                    final_severity = scan_result['severity']

        # Generate summary and recommendations
        summary = self._generate_summary(results, total_violations)
        recommendations = self._generate_recommendations(results)

        # Track threats
        if total_violations > 0:
            self.threat_count += 1

        # Compile comprehensive report
        report = {
            'text_length': len(text),
            'scan_timestamp': timestamp,
            'threats_detected': total_violations > 0,
            'total_violations': total_violations,
            'severity': final_severity,
            'scan_results': results,
            'summary': summary,
            'recommendations': recommendations,
            'safe_to_proceed': total_violations == 0,
            'metadata': {
                'scan_count': self.scan_count,
                'threat_count': self.threat_count,
                'scan_types_used': scans_to_run
            }
        }

        # Log if enabled
        if self.config['logging']['enabled']:
            self._log_event(report)

        return report

    def _update_severity(self, new_severity: str, current: SeverityLevel) -> SeverityLevel:
        """Update severity to highest level."""
        severity_order = {
            'LOW': 0,
            'MEDIUM': 1,
            'HIGH': 2,
            'CRITICAL': 3
        }

        if severity_order.get(new_severity, 0) > severity_order.get(current.value, 0):
            return SeverityLevel[new_severity]
        return current

    def _generate_summary(self, results: Dict, total_violations: int) -> str:
        """Generate human-readable summary of scan results."""
        if total_violations == 0:
            return "No security threats detected. Content appears safe."

        threat_types = []
        for category, result in results.items():
            if result.get('threat_detected'):
                count = result.get('count', 0)
                threat_types.append(f"{category.replace('_', ' ').title()} ({count})")

        threats_str = ", ".join(threat_types)
        return f"Detected {total_violations} security violation(s): {threats_str}"

    def _generate_recommendations(self, results: Dict) -> List[str]:
        """Generate actionable security recommendations."""
        recommendations = []

        if results.get('prompt_injection', {}).get('threat_detected'):
            recommendations.append("Sanitize user input to remove instruction manipulation attempts")
            recommendations.append("Implement input validation layer before processing")

        if results.get('sensitive_data', {}).get('threat_detected'):
            recommendations.append("Remove or redact sensitive data (API keys, credentials)")
            recommendations.append("Use environment variables or secure vaults for secrets")

        if results.get('sql_injection', {}).get('threat_detected'):
            recommendations.append("Use parameterized queries with bound parameters")
            recommendations.append("Never concatenate user input directly into SQL queries")

        if results.get('command_injection', {}).get('threat_detected'):
            recommendations.append("Avoid executing shell commands with user input")
            recommendations.append("Use safer alternatives or strict input validation")

        if not recommendations:
            recommendations.append("Continue monitoring for security threats")

        return recommendations

    def _log_event(self, report: Dict):
        """Log security event to file."""
        try:
            log_path = self.config['logging']['log_path']
            log_entry = {
                'timestamp': report['scan_timestamp'],
                'event_type': 'SECURITY_SCAN',
                'severity': report['severity'],
                'threats_detected': report['threats_detected'],
                'total_violations': report['total_violations'],
                'summary': report['summary']
            }

            with open(log_path, 'a') as f:
                f.write(json.dumps(log_entry) + '\n')

        except Exception as e:
            print(f"Warning: Failed to log event: {e}")

    # ========================================================================
    # STATISTICS
    # ========================================================================

    def get_statistics(self) -> Dict:
        """Get scanner statistics."""
        return {
            'total_scans': self.scan_count,
            'threats_detected': self.threat_count,
            'threat_rate': f"{(self.threat_count / self.scan_count * 100):.1f}%" if self.scan_count > 0 else "0%"
        }


# ============================================================================
# CLI USAGE
# ============================================================================

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description='Security Guardian - Threat Detection')
    parser.add_argument('text', nargs='?', help='Text to scan')
    parser.add_argument('--file', help='File to scan')
    parser.add_argument('--config', help='Path to config JSON')
    parser.add_argument('--types', help='Comma-separated scan types')

    args = parser.parse_args()

    scanner = SecurityScanner(config_path=args.config)

    # Get text to scan
    if args.file:
        with open(args.file, 'r') as f:
            text_to_scan = f.read()
    elif args.text:
        text_to_scan = args.text
    else:
        # Interactive mode
        print("Security Guardian - Interactive Mode")
        print("Enter text to scan (Ctrl+D to finish):")
        text_to_scan = input()

    # Parse scan types
    scan_types = None
    if args.types:
        scan_types = [t.strip() for t in args.types.split(',')]

    # Run scan
    result = scanner.comprehensive_scan(text_to_scan, scan_types=scan_types)

    # Display results
    print("\n" + "=" * 70)
    print("SECURITY SCAN RESULTS")
    print("=" * 70)
    print(f"Text length: {result['text_length']} characters")
    print(f"Timestamp: {result['scan_timestamp']}")
    print(f"Threats detected: {'YES' if result['threats_detected'] else 'NO'}")

    if result['threats_detected']:
        print(f"Severity: {result['severity']}")
        print(f"Total violations: {result['total_violations']}")
        print(f"\nSummary: {result['summary']}")

        print("\nRecommendations:")
        for i, rec in enumerate(result['recommendations'], 1):
            print(f"  {i}. {rec}")

        print(f"\nSafe to proceed: {'YES' if result['safe_to_proceed'] else 'NO'}")
    else:
        print("\n✅ No security threats detected. Content appears safe.")

    print("=" * 70)
