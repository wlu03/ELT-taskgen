ARG SWE_BASE_IMAGE
ARG TERRAFORM_IMAGE
FROM ${TERRAFORM_IMAGE} AS provider_mirror
FROM ${SWE_BASE_IMAGE}
RUN python -m pip install --no-cache-dir swe-rex==1.4.0 flake8==7.3.0
COPY --from=provider_mirror /opt/terraform/providers /opt/terraform/providers
COPY --from=provider_mirror /etc/terraform.rc /etc/terraform.rc
ENV TF_CLI_CONFIG_FILE=/etc/terraform.rc CHECKPOINT_DISABLE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
