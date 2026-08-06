import { Link } from 'react-router-dom'

export function PrivacyPage() {
  return (
    <div className="min-h-screen bg-gray-950 text-gray-100">
      <div className="max-w-4xl mx-auto px-6 py-12">
        {/* Header */}
        <div className="mb-12">
          <Link to="/connect" className="text-brand-400 hover:text-brand-300 text-sm font-medium mb-4 inline-block">
            ← Back to Home
          </Link>
          <h1 className="text-4xl font-bold text-white mt-4 mb-2">Privacy Policy</h1>
          <p className="text-gray-400 text-sm">Last updated: June 16, 2026</p>
        </div>

        {/* Content */}
        <div className="bg-gray-900 rounded-xl border border-gray-800 p-8 space-y-8">
          {/* Introduction */}
          <section>
            <h2 className="text-2xl font-bold text-white mb-4">Introduction</h2>
            <p className="text-gray-300 leading-relaxed">
              Health Dashboard ("we," "us," "our," or "Application") is committed to protecting your privacy. This Privacy Policy explains how we collect, use, disclose, and safeguard your information when you use our web application.
            </p>
            <p className="text-gray-300 leading-relaxed mt-4">
              Please read this Privacy Policy carefully. If you do not agree with our policies and practices, please do not use our Application.
            </p>
          </section>

          {/* Data Collection */}
          <section>
            <h2 className="text-2xl font-bold text-white mb-4">1. What Data We Collect</h2>
            <p className="text-gray-300 leading-relaxed mb-4">
              We collect health and fitness data from your Google Health account with your explicit consent. This data includes:
            </p>
            <ul className="space-y-2 ml-4">
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span><strong className="text-white">Steps:</strong> Daily step counts and activity data</span>
              </li>
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span><strong className="text-white">Heart Rate:</strong> Heart rate measurements and trends</span>
              </li>
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span><strong className="text-white">Sleep:</strong> Sleep duration, quality, and sleep stage data</span>
              </li>
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span><strong className="text-white">Workouts:</strong> Exercise activity, duration, intensity, and calories burned</span>
              </li>
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span><strong className="text-white">Weight:</strong> Body weight measurements over time</span>
              </li>
            </ul>
            <p className="text-gray-300 leading-relaxed mt-4">
              We do not collect any other personal information beyond what you explicitly authorize through Google Health.
            </p>
          </section>

          {/* Data Storage */}
          <section>
            <h2 className="text-2xl font-bold text-white mb-4">2. How We Store and Protect Your Data</h2>
            <p className="text-gray-300 leading-relaxed mb-4">
              <strong className="text-white">Database Storage:</strong> All your health data is stored in Supabase (a secure PostgreSQL-based platform). Data is only associated with your unique user ID. Access to your data is enforced in application code — every database query is scoped to your user ID, and our backend API requires an authenticated session for all requests.
            </p>
            <p className="text-gray-300 leading-relaxed mb-4">
              <strong className="text-white">OAuth Tokens:</strong> OAuth tokens from Google Health are encrypted and stored server-side. These tokens are never exposed to your browser and are only used by our backend to sync your health data.
            </p>
            <p className="text-gray-300 leading-relaxed mb-4">
              <strong className="text-white">Encryption:</strong> All data is transmitted over HTTPS. Sensitive credentials and tokens are encrypted at rest in our database.
            </p>
            <p className="text-gray-300 leading-relaxed">
              <strong className="text-white">Access Control:</strong> Only our backend server can access your data. Your browser communicates only through our API. All API endpoints require an authenticated session, and every database query is filtered to your user account.
            </p>
          </section>

          {/* Data Retention */}
          <section>
            <h2 className="text-2xl font-bold text-white mb-4">3. Data Retention and Deletion</h2>
            <p className="text-gray-300 leading-relaxed mb-4">
              <strong className="text-white">Retention:</strong> We retain your health data as long as your account is active. Your data is synced and updated automatically during scheduled sync runs (typically every 3 hours).
            </p>
            <p className="text-gray-300 leading-relaxed mb-4">
              <strong className="text-white">Your Deletion Rights:</strong> You have three options in Settings:
            </p>
            <ul className="space-y-2 ml-4">
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span><strong className="text-white">Disconnect Google Health:</strong> Revokes your Google Health authorization and logs you out. Your previously synced health data remains stored in the application.</span>
              </li>
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span><strong className="text-white">Delete Health Data:</strong> Permanently removes all synced health records, your profile, and personal health notes while keeping your account active. Also revokes your Google Health connection.</span>
              </li>
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span><strong className="text-white">Delete Account:</strong> Permanently deletes your account and all associated data.</span>
              </li>
            </ul>
            <p className="text-gray-300 leading-relaxed mt-4">
              Deletions are irreversible and take effect immediately.
            </p>
          </section>

          {/* Third-Party Services */}
          <section>
            <h2 className="text-2xl font-bold text-white mb-4">4. Third-Party Services</h2>
            <p className="text-gray-300 leading-relaxed mb-4">
              Our Application integrates with the following third-party services:
            </p>
            <ul className="space-y-3 ml-4">
              <li className="text-gray-300">
                <strong className="text-white block">Google Health API:</strong>
                <span>We use the Google Health (Google Fit) API to access your health data with your consent. Google's privacy practices are governed by their Privacy Policy.</span>
              </li>
              <li className="text-gray-300">
                <strong className="text-white block">Supabase:</strong>
                <span>We use Supabase for database hosting and authentication. Your data is stored in their secure infrastructure. Supabase's privacy practices are governed by their Privacy Policy.</span>
              </li>
              <li className="text-gray-300">
                <strong className="text-white block">Hugging Face:</strong>
                <span>We use Hugging Face to host and deploy our application. Additionally, when you use the AI assistant features (Morning Brief, Nightly Brief, and Chat), a summary of your recent health metrics, profile information, and personal health notes is sent to Hugging Face's AI inference service to generate responses. This data is transmitted over HTTPS but is processed by Hugging Face's servers. If you prefer not to share this data, do not use the AI assistant features. Hugging Face's privacy practices are governed by their Privacy Policy.</span>
              </li>
            </ul>
            <p className="text-gray-300 leading-relaxed mt-4">
              We do not share your health data with any other third parties for marketing, advertising, or any purpose other than providing the Application's core functionality.
            </p>
          </section>

          {/* Data Sharing */}
          <section>
            <h2 className="text-2xl font-bold text-white mb-4">5. Data Sharing and Disclosure</h2>
            <p className="text-gray-300 leading-relaxed mb-4">
              <strong className="text-white">No Sale of Data:</strong> We do not sell, trade, or rent your personal health data to third parties for any reason.
            </p>
            <p className="text-gray-300 leading-relaxed mb-4">
              <strong className="text-white">Service Providers:</strong> We only share data with service providers who assist us in operating our Application and are contractually obligated to protect your data.
            </p>
            <p className="text-gray-300 leading-relaxed mb-4">
              <strong className="text-white">Legal Compliance:</strong> We may disclose your information if required by law, regulation, or court order, or if we believe in good faith that such disclosure is necessary to protect our rights, your safety, or the safety of others.
            </p>
          </section>

          {/* User Rights */}
          <section>
            <h2 className="text-2xl font-bold text-white mb-4">6. Your Privacy Rights</h2>
            <p className="text-gray-300 leading-relaxed mb-4">
              Depending on your location, you may have the following rights:
            </p>
            <ul className="space-y-2 ml-4">
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span><strong className="text-white">Right to Access:</strong> You can access and download your health data through the Application</span>
              </li>
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span><strong className="text-white">Right to Delete:</strong> You can delete your data and account as described in Section 3</span>
              </li>
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span><strong className="text-white">Right to Revoke Consent:</strong> You can disconnect your Google Health account at any time via the Settings page</span>
              </li>
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span><strong className="text-white">Right to Be Informed:</strong> You have the right to know what data we collect and how we use it</span>
              </li>
            </ul>
          </section>

          {/* Security */}
          <section>
            <h2 className="text-2xl font-bold text-white mb-4">7. Security</h2>
            <p className="text-gray-300 leading-relaxed mb-4">
              We implement comprehensive security measures to protect your data:
            </p>
            <ul className="space-y-2 ml-4">
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span>HTTPS encryption for all data in transit</span>
              </li>
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span>Application-level access control ensuring all queries are scoped to your authenticated user account</span>
              </li>
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span>Encrypted storage of OAuth tokens</span>
              </li>
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span>Authentication and authorization checks on all API requests</span>
              </li>
              <li className="text-gray-300 flex items-start gap-3">
                <span className="text-brand-400 mt-1 shrink-0">•</span>
                <span>Regular security reviews and monitoring</span>
              </li>
            </ul>
            <p className="text-gray-300 leading-relaxed mt-4">
              However, no method of transmission over the Internet is 100% secure. We cannot guarantee absolute security of your data.
            </p>
          </section>

          {/* Children */}
          <section>
            <h2 className="text-2xl font-bold text-white mb-4">8. Children's Privacy</h2>
            <p className="text-gray-300 leading-relaxed">
              Our Application is not intended for users under the age of 13. We do not knowingly collect personal information from children under 13. If we become aware that we have collected information from a child under 13, we will take steps to delete such information and terminate the child's account.
            </p>
          </section>

          {/* Changes */}
          <section>
            <h2 className="text-2xl font-bold text-white mb-4">9. Changes to This Privacy Policy</h2>
            <p className="text-gray-300 leading-relaxed">
              We may update this Privacy Policy from time to time to reflect changes in our practices or for other operational, legal, or regulatory reasons. We will notify you of any material changes by posting the updated Privacy Policy on this page and updating the "Last updated" date. Your continued use of the Application following the posting of a revised Privacy Policy means you accept and agree to the changes.
            </p>
          </section>

          {/* Contact */}
          <section>
            <h2 className="text-2xl font-bold text-white mb-4">10. Contact Us</h2>
            <p className="text-gray-300 leading-relaxed mb-4">
              If you have questions, concerns, or requests regarding this Privacy Policy or our privacy practices, please contact us at:
            </p>
            <div className="bg-gray-800/50 rounded-lg p-4 border border-gray-700">
              <p className="text-gray-300">
                <strong className="text-white">Email:</strong>{' '}
                <a href="mailto:privacy@example.com" className="text-brand-400 hover:text-brand-300">
                  privacy@example.com
                </a>
              </p>
            </div>
            <p className="text-gray-300 leading-relaxed mt-4">
              We will respond to your inquiry within 30 days or as required by applicable law.
            </p>
          </section>

          {/* Footer */}
          <div className="border-t border-gray-800 pt-8 mt-8">
            <p className="text-gray-500 text-sm">
              This Privacy Policy is effective as of June 6, 2026, and supersedes all previous privacy policies.
            </p>
          </div>
        </div>

        {/* Navigation Footer */}
        <div className="mt-8 flex justify-center">
          <Link
            to="/connect"
            className="inline-block px-6 py-2 bg-brand-500 hover:bg-brand-600 text-white font-medium rounded-lg transition-colors"
          >
            Back to Home
          </Link>
        </div>
      </div>
    </div>
  )
}
