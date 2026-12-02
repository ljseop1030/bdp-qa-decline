# Upload and reproduction references

The GitHub and Windows upload instructions were checked against these primary sources on 2026-12-02. The observed data counts and timings come from the retained project evidence, rather than these software documents.

| Topic | Primary source |
| --- | --- |
| Repository's agreed R1 paths and data policy | [README at inspected base commit](https://github.com/ljseop1030/bdp-qa-decline/blob/4824ecc4644a4f5398455c6b11384e8b2831d124/README.md) |
| Clone with Git | [GitHub cloning documentation](https://docs.github.com/en/repositories/creating-and-managing-repositories/cloning-a-repository) |
| Windows Git installation | [Git for Windows](https://git-scm.com/install/windows) |
| Attribute precedence, recursive patterns, and disabling EOL conversion | [Git gitattributes](https://git-scm.com/docs/gitattributes) |
| Repository file-size limits and Release assets | [GitHub large files](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github) |
| Create a Release and choose its target | [GitHub release management](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository) |
| Optional CLI Release upload | [gh release create](https://cli.github.com/manual/gh_release_create) and [gh release edit](https://cli.github.com/manual/gh_release_edit) |
| HTTPS authentication on the Windows host | [GitHub credential caching](https://docs.github.com/en/get-started/git-basics/caching-your-github-credentials-in-git) |
| Process-scoped execution policy | [PowerShell 5.1 execution policies](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_execution_policies?view=powershell-5.1) |
| Explicit unblocking of inspected scripts | [PowerShell 5.1 Unblock-File](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/unblock-file?view=powershell-5.1) |

The course execution rule and explicit permission to extract plain XML on the host were supplied by the project owner in the conversation. They are recorded as project-provided requirements, not independently fetched university policy.

The original pipeline's environment and source-specific references are retained in [the reproduction manual](REPRODUCTION_MANUAL_EN.md) and [the acquisition instructions](../../../data_acquisition/selected24/DATA_ACQUISITION.md).
