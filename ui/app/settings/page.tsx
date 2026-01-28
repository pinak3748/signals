'use client';

import { useState } from 'react';
import { Plus, X } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Separator } from '@/components/ui/separator';
import { Switch } from '@/components/ui/switch';

export default function SettingsPage() {
  const [slackChannels, setSlackChannels] = useState([
    '#customer-support',
    '#sales-team',
  ]);
  const [clientEmails, setClientEmails] = useState([
    'client@company.com',
    'contact@business.com',
  ]);
  const [teamEmails, setTeamEmails] = useState([
    'team@mycompany.com',
    'support@mycompany.com',
  ]);
  const [clientPriority, setClientPriority] = useState(true);

  const [newSlackChannel, setNewSlackChannel] = useState('');
  const [newClientEmail, setNewClientEmail] = useState('');
  const [newTeamEmail, setNewTeamEmail] = useState('');

  const removeItem = (
    list: string[],
    setter: (list: string[]) => void,
    item: string
  ) => {
    setter(list.filter((i) => i !== item));
  };

  const addItem = (
    list: string[],
    setter: (list: string[]) => void,
    value: string,
    clearInput: () => void
  ) => {
    if (value.trim()) {
      setter([...list, value.trim()]);
      clearInput();
    }
  };

  return (
    <div className="max-w-4xl p-6">
      <div className="mb-8">
        <h1 className="mb-2 text-2xl font-semibold">Settings and Rules</h1>
        <p className="text-muted-foreground text-sm">
          This is the only place complexity is allowed. But even here, keep it
          human.
        </p>
      </div>

      {/* Project Level Settings */}
      <section className="mb-12">
        <h2 className="mb-4 text-lg font-semibold">Project Level Settings</h2>

        <div className="space-y-6">
          {/* Slack Channels */}
          <Card className="p-4">
            <Label className="mb-3 block text-sm font-medium">
              Slack channels monitored
            </Label>
            <div className="mb-3 flex flex-wrap gap-2">
              {slackChannels.map((channel) => (
                <Badge key={channel} variant="secondary" className="gap-1 pr-1">
                  {channel}
                  <button
                    onClick={() =>
                      removeItem(slackChannels, setSlackChannels, channel)
                    }
                    className="hover:bg-muted ml-1 rounded p-0.5"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </Badge>
              ))}
            </div>
            <div className="flex gap-2">
              <Input
                placeholder="Add channel (e.g., #general)"
                value={newSlackChannel}
                onChange={(e) => setNewSlackChannel(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    addItem(
                      slackChannels,
                      setSlackChannels,
                      newSlackChannel,
                      () => setNewSlackChannel('')
                    );
                  }
                }}
                className="flex-1"
              />
              <Button
                size="sm"
                onClick={() =>
                  addItem(
                    slackChannels,
                    setSlackChannels,
                    newSlackChannel,
                    () => setNewSlackChannel('')
                  )
                }
              >
                <Plus className="h-4 w-4" />
              </Button>
            </div>
          </Card>

          {/* Client Emails */}
          <Card className="p-4">
            <Label className="mb-3 block text-sm font-medium">
              Client email addresses
            </Label>
            <div className="mb-3 flex flex-wrap gap-2">
              {clientEmails.map((email) => (
                <Badge key={email} variant="secondary" className="gap-1 pr-1">
                  {email}
                  <button
                    onClick={() =>
                      removeItem(clientEmails, setClientEmails, email)
                    }
                    className="hover:bg-muted ml-1 rounded p-0.5"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </Badge>
              ))}
            </div>
            <div className="flex gap-2">
              <Input
                type="email"
                placeholder="Add client email"
                value={newClientEmail}
                onChange={(e) => setNewClientEmail(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    addItem(clientEmails, setClientEmails, newClientEmail, () =>
                      setNewClientEmail('')
                    );
                  }
                }}
                className="flex-1"
              />
              <Button
                size="sm"
                onClick={() =>
                  addItem(clientEmails, setClientEmails, newClientEmail, () =>
                    setNewClientEmail('')
                  )
                }
              >
                <Plus className="h-4 w-4" />
              </Button>
            </div>
          </Card>

          {/* Team Emails */}
          <Card className="p-4">
            <Label className="mb-3 block text-sm font-medium">
              Internal team emails
            </Label>
            <div className="mb-3 flex flex-wrap gap-2">
              {teamEmails.map((email) => (
                <Badge key={email} variant="secondary" className="gap-1 pr-1">
                  {email}
                  <button
                    onClick={() => removeItem(teamEmails, setTeamEmails, email)}
                    className="hover:bg-muted ml-1 rounded p-0.5"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </Badge>
              ))}
            </div>
            <div className="flex gap-2">
              <Input
                type="email"
                placeholder="Add team email"
                value={newTeamEmail}
                onChange={(e) => setNewTeamEmail(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    addItem(teamEmails, setTeamEmails, newTeamEmail, () =>
                      setNewTeamEmail('')
                    );
                  }
                }}
                className="flex-1"
              />
              <Button
                size="sm"
                onClick={() =>
                  addItem(teamEmails, setTeamEmails, newTeamEmail, () =>
                    setNewTeamEmail('')
                  )
                }
              >
                <Plus className="h-4 w-4" />
              </Button>
            </div>
          </Card>

          {/* Client Priority Toggle */}
          <Card className="p-4">
            <div className="flex items-center justify-between">
              <div>
                <Label className="text-sm font-medium">
                  Client priority toggle
                </Label>
                <p className="text-muted-foreground mt-1 text-sm">
                  Automatically prioritize messages from client addresses
                </p>
              </div>
              <Switch
                checked={clientPriority}
                onCheckedChange={setClientPriority}
              />
            </div>
          </Card>
        </div>
      </section>

      <Separator className="my-8" />

      {/* Global Rules */}
      <section>
        <h2 className="mb-4 text-lg font-semibold">Global Rules</h2>
        <p className="text-muted-foreground mb-6 text-sm">
          Rules should read like sentences, not logic blocks.
        </p>

        <div className="space-y-3">
          <Card className="p-4">
            <div className="flex items-center justify-between">
              <span className="text-sm">
                Client messages always high priority
              </span>
              <Switch defaultChecked />
            </div>
          </Card>

          <Card className="p-4">
            <div className="flex items-center justify-between">
              <span className="text-sm">Do not create tasks if I replied</span>
              <Switch defaultChecked />
            </div>
          </Card>

          <Card className="p-4">
            <div className="flex items-center justify-between gap-4">
              <span className="text-sm">Group messages within 10 minutes</span>
              <Switch defaultChecked />
            </div>
          </Card>

          <Card className="p-4">
            <div className="flex items-center justify-between">
              <span className="text-sm">Ignore acknowledgements</span>
              <Switch defaultChecked />
            </div>
          </Card>
        </div>

        <Button variant="outline" className="mt-4 bg-transparent" size="sm">
          <Plus className="mr-2 h-4 w-4" />
          Add custom rule
        </Button>
      </section>
    </div>
  );
}
