"use client";

import type { ModelPreference, Role } from "@/types/agent";

type Props = {
  documents: boolean;
  roles: Role[];
  roleId: string;
  model: ModelPreference;
  onRoleChange: (roleId: string) => void;
  onModelChange: (model: ModelPreference) => void;
};

export function RoleModelSelector({
  documents,
  roles,
  roleId,
  model,
  onRoleChange,
  onModelChange,
}: Props) {
  return (
    <div className="selectors">
      <label>
        ROLE
        <select disabled={documents} value={roleId} onChange={(event) => onRoleChange(event.target.value)}>
          {roles.map((role) => (
            <option key={role.role_id} value={role.role_id}>
              {role.title}
              {role.corpus_ready ? "" : " · corpus coming soon"}
            </option>
          ))}
        </select>
      </label>
      <label>
        MODEL
        <select
          disabled={documents}
          value={documents ? "qwen" : model}
          onChange={(event) => onModelChange(event.target.value as ModelPreference)}
        >
          <option value="gemini">Gemini</option>
          <option value="qwen">Qwen</option>
          <option value="auto">Auto (Gemini first)</option>
        </select>
      </label>
    </div>
  );
}
