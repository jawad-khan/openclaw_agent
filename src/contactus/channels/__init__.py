"""Channel adapters for multi-channel intake and reply delivery.

Each channel self-activates only when its credentials are present in the
environment. The triage core (classify -> route -> draft) is channel-agnostic;
channels only handle intake (poll/webhook) and reply delivery.
"""
