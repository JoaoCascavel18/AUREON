# Initial alpha release gate

Candidate: 0.1.0-alpha.1 (unreleased).

Required before first public push:
- MIT license approved; copyright notice uses repository-owner handle JoaoCascavel18 (confirm attribution before publication).
- Review exact candidate file list and content; exclude local outputs, environment, keys and credentials.
- Review code, workflow permissions, third-party action pins and external contribution settings.
- Verify regression suite and all synthetic examples.
- Confirm Git author identity and privacy-safe email before local commit.
- Obtain explicit publication authorization and enable write access only for the AUREON deploy key.
- Push only the reviewed candidate to the AUREON repository.

After first push, verify hosted CI on all declared Python versions. Do not describe CI as passing before actual hosted results. Keep releases and tags separate from initial publication; no package registry publication is authorized.

The project is a synthetic research prototype, not a trading system. Actual market provenance, execution calibration, independent preregistration, final integrated A08 evaluation, and review of last corrections remain open.

# 0.2.0-alpha.1 candidate gate

The original public alpha is retained. The next candidate is built and validated locally only. Review exact tracked contents, tests, synthetic examples, wheel and source distribution; install in an isolated environment without dependencies; verify SHA-256 and license metadata. Hosted CI on Python 3.11–3.14, final independent review and explicit maintainer publication authorization remain required. Do not tag, merge, publish packages, or push directly to main before authorization. No data downloads or real market admission are included.
